import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Activity from "./pages/Activity";
import Assistant from "./pages/Assistant";
import Dashboard from "./pages/Dashboard";
import Datasets from "./pages/Datasets";
import Login from "./pages/Login";
import Pipelines from "./pages/Pipelines";
import Predictive from "./pages/Predictive";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="/datasets" element={<Datasets />} />
        <Route path="/pipelines" element={<Pipelines />} />
        <Route path="/assistant" element={<Assistant />} />
        <Route path="/predictive" element={<Predictive />} />
        <Route path="/activity" element={<Activity />} />
      </Route>
    </Routes>
  );
}
