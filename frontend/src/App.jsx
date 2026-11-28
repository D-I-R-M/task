import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import Overview from "./pages/Overview.jsx";
import Inventory from "./pages/Inventory.jsx";
import AssetDetail from "./pages/AssetDetail.jsx";
import Plan from "./pages/Plan.jsx";
import Method from "./pages/Method.jsx";

export default function App() {
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">⚡</span>
          <div>
            <div className="brand-name">Substation Asset Planner</div>
            <div className="brand-sub">Condition-based risk &amp; maintenance planning</div>
          </div>
        </div>
        <nav>
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/assets">Inventory</NavLink>
          <NavLink to="/plan">Plan</NavLink>
          <NavLink to="/method">Method</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/assets" element={<Inventory />} />
          <Route path="/assets/:id" element={<AssetDetail />} />
          <Route path="/plan" element={<Plan />} />
          <Route path="/method" element={<Method />} />
        </Routes>
      </main>
      <footer className="foot">
        Synthetic data for a fictional utility. Method after Ofgem CNAIM; DGA limits IEEE C57.104-2008.
      </footer>
    </div>
  );
}
