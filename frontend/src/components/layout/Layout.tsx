import React, { useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import TopNavBar from "./TopNavBar";
import AliasModal from "../ui/AliasModal";
import { useSession } from "../../api/session";

const Layout: React.FC = () => {
  const alias = useSession()?.actor.alias ?? null;
  const [isAliasModalOpen, setIsAliasModalOpen] = useState(false);

  const location = useLocation();
  const isGameRoute = location.pathname === "/";

  return (
    <div className={`app-shell ${!isGameRoute ? "no-sidebar" : ""}`}>
      <TopNavBar alias={alias} onEditAlias={() => setIsAliasModalOpen(true)} />

      <Outlet />

      {isAliasModalOpen && <AliasModal onClose={() => setIsAliasModalOpen(false)} />}
    </div>
  );
};

export default Layout;
