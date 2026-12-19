from __future__ import annotations

from collections.abc import Iterable
from typing import cast

import torch
import torch.nn as nn
import torch.nn.functional as F

try:
    from torch_geometric.data import Batch, Data
    from torch_geometric.nn import SAGEConv, global_add_pool, global_max_pool, global_mean_pool

    HAS_PYG = True
except ImportError:
    HAS_PYG = False


def batch_graphs(graphs: Iterable[Data]) -> Data:
    """PyG dynamically inherits the input Data class when it builds a Batch."""
    return cast(Data, Batch.from_data_list(list(graphs)))


def grid_tensor_to_pyg_data(state_tensor):
    """
    Converts a single (9, M, N) dense grid tensor into a sparse PyG Data object.
    state_tensor: (9, M, N)
    Channels: 0: mask, 1: deg_orth, 2: deg_diag, 3: boundary_depth,
              4: radial_center_dist, 5: tarjan_split_balance,
              6: cut_frontier_proximity, 7: aspect_ratio_inv, 8: component_solidity
    """
    if not HAS_PYG:
        raise ImportError("torch_geometric is required for GNN representation.")

    channels, m, n = state_tensor.shape
    assert channels == 9, f"Expected 9 channels, got {channels}"

    device = state_tensor.device

    # Active vertices where mask (channel 0) == 1
    active_indices_2d = torch.nonzero(state_tensor[0] == 1, as_tuple=False)  # shape (V, 2)
    V = active_indices_2d.size(0)

    if V == 0:
        x = torch.zeros((0, 8), dtype=torch.float32, device=device)
        edge_index = torch.zeros((2, 0), dtype=torch.long, device=device)
        coords = torch.zeros((0, 2), dtype=torch.long, device=device)
        flat_indices = torch.zeros((0,), dtype=torch.long, device=device)
        legal_mask = torch.zeros((0,), dtype=torch.bool, device=device)
        return Data(
            x=x,
            edge_index=edge_index,
            coords=coords,
            flat_indices=flat_indices,
            legal_mask=legal_mask,
            m=m,
            n=n,
        )

    coords = active_indices_2d.clone()

    # 1D flattened positional indices (from 0 to M*N-1)
    flat_indices = active_indices_2d[:, 0] * n + active_indices_2d[:, 1]

    # Map from 2D coordinate -> vertex index in 0..V-1
    coord_to_idx = torch.full((m, n), -1, dtype=torch.long, device=device)
    coord_to_idx[active_indices_2d[:, 0], active_indices_2d[:, 1]] = torch.arange(V, device=device)

    # Extract topological node features (Channels 1 to 8) for active vertices
    x = state_tensor[1:, active_indices_2d[:, 0], active_indices_2d[:, 1]].T.clone().detach()

    # Build edge_index (4-way connectivity) via shifted-mask adjacency
    mask = state_tensor[0] == 1
    horiz = mask[:, :-1] & mask[:, 1:]
    vert = mask[:-1, :] & mask[1:, :]

    h_src = coord_to_idx[:, :-1][horiz]
    h_dst = coord_to_idx[:, 1:][horiz]
    v_src = coord_to_idx[:-1, :][vert]
    v_dst = coord_to_idx[1:, :][vert]

    src = torch.cat([h_src, h_dst, v_src, v_dst])
    dst = torch.cat([h_dst, h_src, v_dst, v_src])
    edge_index = torch.stack([src, dst]).contiguous()

    return Data(x=x, edge_index=edge_index, coords=coords, flat_indices=flat_indices, m=m, n=n)


class AlphaWolfGNN(nn.Module):
    """
    Size-agnostic Graph Neural Network for Vertex k-Ranking.
    Operates on arbitrary graph sizes without canvas zero-padding.
    Equipped with Global Virtual Supernode and Multi-Scale Value Pooling.
    """

    def __init__(
        self,
        m=None,
        n=None,
        in_channels=8,
        hidden_channels=128,
        num_layers=6,
        use_virtual_node=True,
        **kwargs,
    ):
        super().__init__()
        self.m = m or 10
        self.n = n or 10
        self.hidden_channels = hidden_channels
        self.use_virtual_node = use_virtual_node

        if not HAS_PYG:
            raise ImportError("torch_geometric is required for AlphaWolfGNN.")

        self.conv_in = SAGEConv(in_channels, hidden_channels)

        self.layers = nn.ModuleList(
            [SAGEConv(hidden_channels, hidden_channels) for _ in range(num_layers)]
        )

        if self.use_virtual_node:
            self.virtual_mlps = nn.ModuleList(
                [
                    nn.Sequential(
                        nn.Linear(hidden_channels, hidden_channels),
                        nn.ReLU(),
                        nn.Linear(hidden_channels, hidden_channels),
                    )
                    for _ in range(num_layers)
                ]
            )

        # Policy Head (Outputs a scalar logit per node)
        self.policy_fc1 = nn.Linear(hidden_channels, hidden_channels)
        self.policy_fc2 = nn.Linear(hidden_channels, 1)

        # Value Head (Multi-Scale Pooling: Mean + Max + Sum + log|V| [+ Virtual Node])
        value_in_dim = hidden_channels * 4 + 1 if self.use_virtual_node else hidden_channels * 3 + 1
        self.value_fc1 = nn.Linear(value_in_dim, hidden_channels)
        self.value_fc2 = nn.Linear(hidden_channels, 1)

    def forward(self, batch_data, return_scattered: bool = False):
        """
        Forward pass for size-agnostic GNN.
        batch_data: PyG Data, PyG Batch, or dense Tensor.

        Returns:
          node_p_logits: [Total_Nodes] (scalar logit per active vertex)
          graph_v:       [Batch_Size, 1] (predicted intrinsic rank)
        """
        # Auto-convert raw dense tensors to PyG Batch objects
        if isinstance(batch_data, torch.Tensor):
            data_list = [grid_tensor_to_pyg_data(batch_data[i]) for i in range(batch_data.size(0))]
            batch_data = batch_graphs(data_list)
            batch_data = batch_data.to(next(self.parameters()).device)
            return_scattered = True
        elif hasattr(batch_data, "batch") and batch_data.batch is None:
            batch_data = batch_graphs([batch_data])

        x, edge_index, batch_idx = batch_data.x, batch_data.edge_index, batch_data.batch
        if x is None:
            raise ValueError("AlphaWolf requires node features")
        num_graphs = getattr(batch_data, "num_graphs", 1)
        if batch_idx is None:
            batch_idx = torch.zeros(x.size(0), dtype=torch.long, device=x.device)
            num_graphs = 1

        # 1. Message Passing with Global Virtual Supernode
        if self.use_virtual_node:
            v_global = torch.zeros(
                (num_graphs, self.hidden_channels), dtype=x.dtype, device=x.device
            )

        x = F.relu(self.conv_in(x, edge_index))
        for l_idx, layer in enumerate(self.layers):
            residual = x
            x = layer(x, edge_index)
            if self.use_virtual_node and x.size(0) > 0:
                x = x + v_global[batch_idx]
            x = F.relu(x) + residual  # Skip connection

            if self.use_virtual_node and x.size(0) > 0:
                v_pool = global_mean_pool(x, batch_idx, size=num_graphs)
                v_global = v_global + self.virtual_mlps[l_idx](v_pool)

        # 2. Policy Head: scalar logit per active node
        p = F.relu(self.policy_fc1(x))
        node_p_logits = self.policy_fc2(p).squeeze(-1)  # [Total_Nodes]

        # 3. Value Head (Multi-Scale Pooling: Mean + Max + Sum + log|V| [+ Virtual Node])
        if x.size(0) == 0:
            v_pooled = torch.zeros(
                (num_graphs, self.value_fc1.in_features), dtype=torch.float32, device=x.device
            )
        else:
            mean_p = global_mean_pool(x, batch_idx, size=num_graphs)
            max_p = global_max_pool(x, batch_idx, size=num_graphs)
            sum_p = global_add_pool(x, batch_idx, size=num_graphs)
            node_counts = (
                torch.bincount(batch_idx, minlength=num_graphs).unsqueeze(-1).to(dtype=x.dtype)
            )
            log_v = torch.log(node_counts + 1.0)
            if self.use_virtual_node:
                v_pooled = torch.cat([mean_p, max_p, sum_p, log_v, v_global], dim=-1)
            else:
                v_pooled = torch.cat([mean_p, max_p, sum_p, log_v], dim=-1)

        v = F.relu(self.value_fc1(v_pooled))
        graph_v = self.value_fc2(v)  # [B, 1]

        if return_scattered:
            B = batch_data.num_graphs
            m = getattr(batch_data, "m", self.m)
            n = getattr(batch_data, "n", self.n)
            if isinstance(m, torch.Tensor):
                m = int(m[0].item()) if m.numel() > 0 else self.m
            if isinstance(n, torch.Tensor):
                n = int(n[0].item()) if n.numel() > 0 else self.n
            max_size = m * n
            policy_out = torch.full((B, max_size), -1e9, dtype=torch.float32, device=x.device)
            if x.size(0) > 0 and hasattr(batch_data, "flat_indices"):
                policy_out[batch_idx, batch_data.flat_indices] = node_p_logits
            return policy_out, graph_v

        return node_p_logits, graph_v


class ResBlock(nn.Module):
    # Archived for reference
    def __init__(self, channels):
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
        self.bn1 = nn.BatchNorm2d(channels)
        self.conv2 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
        self.bn2 = nn.BatchNorm2d(channels)

    def forward(self, x):
        residual = x
        out = F.relu(self.bn1(self.conv1(x)))
        out = self.bn2(self.conv2(out))
        out += residual
        out = F.relu(out)
        return out


class AlphaWolfCNN(nn.Module):
    # Archived V1.1 CNN Architecture
    def __init__(self, m=None, n=None, hidden_channels=128, num_res_blocks=6):
        super().__init__()
        # Force 10x10 zero-padded architecture
        self.m = 10
        self.n = 10

        # Input: 5 channels (binary mask, degree, border, component ID, articulation points)
        self.conv_in = nn.Conv2d(5, hidden_channels, kernel_size=3, padding=1)
        self.bn_in = nn.BatchNorm2d(hidden_channels)

        self.res_blocks = nn.ModuleList([ResBlock(hidden_channels) for _ in range(num_res_blocks)])

        # Policy Head (Outputs probabilities over MAX_ROWS * MAX_COLS)
        self.policy_conv = nn.Conv2d(hidden_channels, 2, kernel_size=1)
        self.policy_bn = nn.BatchNorm2d(2)
        self.policy_fc = nn.Linear(2 * self.m * self.n, self.m * self.n)

        # Value Head (Outputs a scalar expected rank)
        self.value_conv = nn.Conv2d(hidden_channels, 1, kernel_size=1)
        self.value_bn = nn.BatchNorm2d(1)
        self.value_fc1 = nn.Linear(1 * self.m * self.n, hidden_channels)
        self.value_fc2 = nn.Linear(hidden_channels, 1)

    def forward(self, x):
        # x shape: (batch_size, 1, m, n)
        x = F.relu(self.bn_in(self.conv_in(x)))
        for block in self.res_blocks:
            x = block(x)

        # Policy
        p = F.relu(self.policy_bn(self.policy_conv(x)))
        p = p.view(p.size(0), -1)
        p = self.policy_fc(p)

        # Value
        v = F.relu(self.value_bn(self.value_conv(x)))
        v = v.view(v.size(0), -1)
        v = F.relu(self.value_fc1(v))
        v = self.value_fc2(v)

        return p, v


# Alias the active model
AlphaWolfNet = AlphaWolfGNN
