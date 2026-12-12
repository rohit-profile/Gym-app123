(() => {
  "use strict";
  const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2, minimumFractionDigits: 0 });
  const data = JSON.parse(document.getElementById("chart-data").textContent);
  const GOLD = "#e0ba62", GREEN = "#2fd67c", SILVER = "#9fb4d8", RED = "#ff6b6b";

  if (window.Chart) {
    Chart.defaults.color = "#9a99a3";
    Chart.defaults.borderColor = "rgba(255,255,255,.07)";
    Chart.defaults.font.family = "Manrope, system-ui, sans-serif";
    const draw = (id, type, labels, sets, money) => {
      const canvas = document.getElementById(id);
      if (!canvas) return;
      new Chart(canvas, {
        type,
        data: { labels, datasets: sets },
        options: {
          responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
          plugins: {
            legend: { display: sets.length > 1 },
            tooltip: money ? { callbacks: { label: (c) => `${c.dataset.label}: ${rupees.format(c.parsed.y)}` } } : {},
          },
          scales: { x: { grid: { display: false } }, y: { beginAtZero: true, ticks: money ? { callback: (v) => rupees.format(v) } : { precision: 0 } } },
        },
      });
    };
    const bar = (label, values, color) => ({ label, data: values, backgroundColor: color, borderRadius: 5, maxBarThickness: 26 });
    const line = (label, values, color) => ({ label, data: values, borderColor: color, backgroundColor: color + "26", fill: true, cubicInterpolationMode: "monotone", borderWidth: 2, pointRadius: 2 });
    draw("c-revenue", "line", data.months, [line("Revenue", data.revenue, GOLD)], true);
    draw("c-fees", "bar", data.months, [bar("Billed", data.billed, SILVER), bar("Received", data.revenue, GREEN)], true);
    draw("c-expenses", "bar", data.months, [bar("Expenses", data.expenses, RED)], true);
    if (data.profit) draw("c-profit", "bar", data.months, [bar("Profit / loss", data.profit, data.profit.map((v) => (v < 0 ? RED : GREEN)))], true);
    draw("c-attendance", "bar", data.days, [bar("Visits", data.attendance, GREEN)], false);
    draw("c-registrations", "bar", data.months, [bar("New members", data.registrations, GOLD)], false);
  }

  const url = document.querySelector("[data-stats]").dataset.stats;
  const refresh = async () => {
    if (document.hidden) return;
    try {
      const response = await fetch(url, { headers: { Accept: "application/json" } });
      if (!response.ok) return;
      const stats = await response.json();
      document.querySelectorAll("[data-key]").forEach((el) => {
        const value = el.dataset.key.split(".").reduce((o, k) => o?.[k], stats);
        if (value !== undefined) el.textContent = "money" in el.dataset ? rupees.format(value) : value;
      });
    } catch { /* offline: keep the last figures */ }
  };
  setInterval(refresh, 30000);
})();
