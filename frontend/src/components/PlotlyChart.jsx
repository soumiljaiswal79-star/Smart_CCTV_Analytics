import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

export default function PlotlyChart({ data, layout = {}, height = 270 }) {
  const containerRef = useRef(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout = {
      paper_bgcolor: "#121620",
      plot_bgcolor: "#0e121a",
      font: {
        color: "#cbd5e1",
        family: "Segoe UI, Roboto, sans-serif",
        size: 11,
      },
      margin: { t: 24, r: 16, b: 38, l: 44 },
      xaxis: {
        gridcolor: "#1e2432",
        linecolor: "#2a3242",
        zerolinecolor: "#2a3242",
      },
      yaxis: {
        gridcolor: "#1e2432",
        linecolor: "#2a3242",
        zerolinecolor: "#2a3242",
      },
      legend: {
        orientation: "h",
        y: -0.24,
        font: { size: 11 },
      },
      height,
      ...layout,
    };

    Plotly.react(el, data, mergedLayout, {
      responsive: true,
      displayModeBar: false,
    });

    const handleResize = () => {
      if (containerRef.current) {
        Plotly.Plots.resize(containerRef.current);
      }
    };
    window.addEventListener("resize", handleResize);
    return () => {
      window.removeEventListener("resize", handleResize);
    };
  }, [data, layout, height]);

  return <div ref={containerRef} style={{ width: "100%", height }} />;
}
