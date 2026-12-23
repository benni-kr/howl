import React from "react";
import "./DocsPage.css";
import { PathExample } from "../components/docs-page/PathExample";
import { StepVisualizer } from "../components/docs-page/StepVisualizer";
import { EliminationTreeExample } from "../components/docs-page/EliminationTree";

const DocsPage: React.FC = () => {
  return (
    <div className="docs-page">
      <div className="docs-header">
        <h1 className="docs-title">Welcome to HOWL</h1>
        <p className="docs-subtitle">
          A crowdsourced scientific tool disguised as a spatial puzzle. By playing the game, you are
          actively helping researchers solve an open mathematical problem in graph theory.
        </p>
      </div>

      <div className="docs-section-card">
        <h2 className="docs-heading-2">How to Play (The Casual Guide)</h2>
        <p>
          You start with an <strong>m &times; n</strong> rectangular grid of blocks. Your goal is to
          cut the grid down until only isolated, single blocks remain.
        </p>

        <ul className="docs-list">
          <li>
            <strong>The Cut:</strong> Select blocks to remove. This splits the board into
            disconnected pieces.
          </li>
          <li>
            <strong>The Score (Rank):</strong> Every block you cut adds to your Rank. Your final
            score is the highest accumulated sequence of cuts any single remaining piece inherited.{" "}
            <em>A lower rank is better!</em>
          </li>
        </ul>

        <div className="docs-features-grid">
          <div className="docs-feature-card">
            <div className="docs-feature-icon">🪄</div>
            <div className="docs-feature-text">
              See a shape the community has already solved? Click it to instantly "vaporize" it
              using the best score the community has ever found.
            </div>
          </div>
          <div className="docs-feature-card">
            <div className="docs-feature-icon">🧮</div>
            <div className="docs-feature-text">
              Sometimes, the backend knows a shape's score is mathematically perfect. This vaporizes
              the shape knowing it can never be improved.
            </div>
          </div>
          <div className="docs-feature-card">
            <div className="docs-feature-icon">🪞</div>
            <div className="docs-feature-text">
              If a cut creates identical subgraphs, you only need to solve one of them!
            </div>
          </div>
          <div className="docs-feature-card">
            <div className="docs-feature-icon">⊇</div>
            <div className="docs-feature-text">
              If one shape fits entirely inside another (under rotation or reflection), you only
              need to solve the larger one.
            </div>
          </div>
        </div>
      </div>

      <div className="docs-section">
        <h2 className="docs-heading-2">The Math Behind the Magic</h2>
        <p>
          While you are cutting shapes, the game engine is calculating{" "}
          <strong>Vertex k-Rankings</strong>. In graph theory, a k-ranking is a labeling of vertices
          using numbers from 1 to k, with a strict rule:{" "}
          <em>
            Any path connecting two vertices with the same number must pass through a vertex with a
            strictly greater number.
          </em>
        </p>

        <PathExample />
        <p className="docs-caption">
          Example: A valid ranking of a 1x5 path. Note how the two "1"s are separated by a "2", and
          the two "1"s on the edges are separated by a "3".
        </p>

        <p style={{ marginTop: "24px" }}>
          The <strong>Rank Number</strong> of a graph is the lowest possible number of labels
          required to rank it. For large grids, finding this exact number is an open mathematical
          problem. Naive computer algorithms quickly run out of memory. Humans, however, are
          exceptionally good at recognizing 2D spatial weaknesses.
        </p>

        <h3 style={{ marginTop: "32px" }}>The Top-Down Approach (Graph Separators)</h3>
        <p>
          Every cell you cut costs one level. Leave at least one cell in the piece. When the cut
          splits it, the resulting pieces can reuse the same levels. A single cell finishes
          automatically and costs one level.
        </p>

        <StepVisualizer />

        <p>
          Cut three cells and finish the two pieces with scores of 4 and 6. Your score is{" "}
          <strong>3 + max(4, 6) = 9</strong>. Improving the 4 to a 3 leaves the total at 9.
          Improving the 6 to a 5 brings it down to 8. A verified score gives an upper bound on the
          lowest possible rank.
        </p>
      </div>

      <div className="docs-section">
        <h2 className="docs-heading-2">The Three Views (Treedepth)</h2>
        <p>
          The math behind HOWL can be visualized in three distinct ways. The physical cuts you make
          are tracked by the <strong>Game Tree</strong>. If we collapse the identical cut nodes into
          a strict vertical hierarchy, we build an <strong>Elimination Tree</strong> (formally known
          as a Treedepth Decomposition). The vertical height of this tree is exactly your final
          score, representing the highest number needed for a valid <strong>k-ranking</strong>!
        </p>

        <EliminationTreeExample />
      </div>

      <div className="docs-section-card">
        <h2 className="docs-heading-2">Decoding the Leaderboards</h2>
        <p>
          The research matrix includes verified AI results and forks. Competition counts original
          player runs and active guests, including in-game shortcuts. Everyone tied for the best
          score earns one first place per grid. A rectangle and its transpose count once.
        </p>
        <p>
          Guest credit lasts until sign-out or session expiry, up to eight hours. Your verified
          research contributions remain. Enter a player name for permanent credit. Anyone can play
          under the same name. To report an attribution dispute, send the maintainer a replay link
          privately.
        </p>
        <p>
          Each matrix cell compares scores for one grid size. A larger grid contains every smaller
          rectangle that fits inside it, so its optimal rank can never be lower than theirs.
        </p>
        <ul className="docs-list">
          <li>
            <strong>Bound Gap</strong> subtracts the mathematical lower bound from the lowest
            recorded rank. A verified solution with a gap of zero is optimal. A positive gap can
            mean a better solution exists or the bound is weak. An exclamation mark flags a rank
            outside the possible range.
            <details
              style={{
                marginTop: "12px",
                background: "var(--bg-inset)",
                padding: "16px",
                borderRadius: "8px",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <summary style={{ cursor: "pointer", fontWeight: "bold", userSelect: "none" }}>
                How the lower bound works
              </summary>
              <div style={{ marginTop: "16px", fontSize: "0.95em", lineHeight: "1.6" }}>
                <p style={{ marginTop: 0 }}>
                  Let <code>m</code> be the shorter side and <code>n</code> the longer side. We take
                  the largest applicable bound, including those for smaller rectangles. For example,
                  a 4×6 grid contains a 4×5 grid of rank 8, so the 4×6 bound is at least 8.
                </p>
                <ul>
                  <li>
                    Paths have rank <code>⌊log₂(n)⌋ + 1</code>.
                  </li>
                  <li>
                    The 2×2, 3×3 and 4×4 squares have ranks 3, 5 and 7. The 4×5 grid has rank 8.
                  </li>
                  <li>
                    For other rectangles with <code>2 ≤ m ≤ 4</code>, add <code>m</code> to the
                    bound for a rectangle of size <code>m × ⌈(n − m) / 2⌉</code>.
                  </li>
                  <li>
                    For <code>m ≥ 5</code>, the contained square gives a lower bound of{" "}
                    <code>⌈(15m − 25) / 9⌉</code>.
                  </li>
                </ul>
              </div>
            </details>
          </li>
          <li>
            <strong>Linear Density (Rank / Longest Edge):</strong> This is the{" "}
            <strong>true scientific metric</strong>. Mathematicians have proven that the rank number
            scales linearly with the length of the grid's edge, not its area. By pushing Linear
            Density as low as possible, players are helping researchers discover the exact missing
            coefficients for these formulas.
          </li>
          <li>
            <strong>Rank Jump:</strong> <code>min(rank - rank_above, rank - rank_left)</code>.
            Measures how much a cell's rank exceeds its smaller neighbors. A difference of 3+
            strongly suggests the solution is suboptimal.
          </li>
          <li>
            <strong>Diag. Jump:</strong> <code>rank - rank_top_left</code>. Shows the rank
            difference to the (m-1, n-1) grid.
          </li>
          <li>
            <strong>Custom Formula:</strong> An interactive metric where you can write a valid
            Math.js expression using: <code>m</code>, <code>n</code>, <code>min_edge</code>,{" "}
            <code>max_edge</code>, and <code>rank</code>.
          </li>
        </ul>
      </div>

      <div className="docs-section">
        <h2 className="docs-heading-2">Real-World Applications</h2>
        <p>
          The Very Large-Scale Integration (VLSI) circuit layout originally motivated the study of
          k-ranking. A VLSI circuit consists of a large number of transistors and wires contained
          within a multi-layer chip. If we treat transistors as vertices and wires as edges in a
          graph, many graph properties map directly to circuit features.
        </p>
        <p>
          Finding minimal graph separators is a key step in minimizing VLSI layout area. Minimizing
          this physical area directly reduces hardware manufacturing expenses.
        </p>
        <p>
          Furthermore, the methods used to study these minimal separators are crucial for optimizing
          software algorithms. This includes parallel scheduling of multi-part product assembly,
          searching for corruptions in partially ordered data structures, parallel query processing,
          and matrix factorizations.
        </p>
      </div>

      <div className="docs-references">
        <h3 className="docs-references-title">References & Further Reading</h3>
        <ul className="docs-references-list">
          <li>
            <strong>[1]</strong> Chen, Sitan. <em>"On the Rank Number of Grid Graphs."</em>{" "}
            arXiv:1208.1814v3 [math.CO] (2013).
          </li>
          <li>
            <strong>[2]</strong> Alpert, H. <em>"Rank numbers of grid graphs."</em> Discrete
            Mathematics 310, no. 23 (2010): 3324-3333.
          </li>
          <li>
            <strong>[3]</strong> Leiserson, C.E. <em>"Area efficient graph layouts for VLSI."</em>{" "}
            In: Proc. 21st Ann. IEEE Symposium, FOCS (1980): 270-281.
          </li>
          <li>
            <strong>[4]</strong> Iyer, A.V., Ratliff, H.D., Vijayan, G.{" "}
            <em>"Optimal node ranking of trees."</em> Information Processing Letters 28 (1988):
            225-229.
          </li>
        </ul>
      </div>

      <div className="docs-references" style={{ marginTop: "32px" }}>
        <h3 className="docs-references-title">Project Notice</h3>
        <p style={{ color: "var(--text-muted)", fontSize: "0.95rem", margin: 0 }}>
          This is a non-commercial academic research project developed as part of a university
          thesis in computer science. All puzzle submissions, community solution data, and graph
          algorithms are used strictly for scientific evaluation and educational demonstration. No
          personal data or tracking cookies are collected.
        </p>
      </div>
    </div>
  );
};

export default DocsPage;
