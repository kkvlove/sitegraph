/* SiteGraph UI: Gantt-style view of the Relate graph + Q&A. No dependencies. */
(function () {
  "use strict";

  var EXAMPLES = [
    "Why is the P1 pier shaft delayed?",
    "What blocks the track slab?",
    "What depends on the trial pile?",
    "Show me the critical path",
    "Which crews are overloaded?",
    "What is at risk?",
    "What starts next?",
    "Project summary",
  ];

  var STATUS_COLOR = {
    done: "#2e7d32",
    "in-progress": "#1565c0",
    delayed: "#c62828",
    planned: "#90a4ae",
  };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function ask(question) {
    var input = document.getElementById("q");
    input.value = question;
    return fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: question }),
    })
      .then(function (r) { return r.json(); })
      .then(showAnswer);
  }

  function showAnswer(res) {
    var box = document.getElementById("answer");
    box.hidden = false;
    document.getElementById("answer-title").textContent = res.title || "Answer";
    document.getElementById("answer-text").textContent = res.answer || "";
    var ev = document.getElementById("answer-evidence");
    ev.innerHTML = "";
    (res.evidence || []).forEach(function (e) {
      ev.appendChild(el("div", "ev", "• " + e));
    });
    document.getElementById("answer-cypher").textContent = res.cypher
      ? "Cypher: " + res.cypher
      : "";
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderChart(data) {
    // One row per task (a proper Gantt): sorted by early start, so the
    // schedule reads top to bottom and no two labels ever collide.
    var tasks = data.nodes
      .filter(function (n) { return n.kind === "task"; })
      .sort(function (a, b) { return a.es - b.es || a.id.localeCompare(b.id); });
    var links = data.links.filter(function (l) { return l.kind === "precedes"; });
    var duration = data.project.dur;

    var LABEL_W = 250, RIGHT = 16, ROW_H = 26, TOP = 8;
    var W = 1080;
    var plotW = W - LABEL_W - RIGHT;
    var H = TOP + tasks.length * ROW_H + 24;

    var rowOf = {};
    tasks.forEach(function (t, i) { rowOf[t.id] = i; });

    function x(day) { return LABEL_W + (day / duration) * plotW; }
    function y(id) { return TOP + rowOf[id] * ROW_H; }

    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.setAttribute("width", "100%");
    svg.setAttribute("height", H);

    function svgEl(tag, attrs) {
      var n = document.createElementNS("http://www.w3.org/2000/svg", tag);
      Object.keys(attrs).forEach(function (k) { n.setAttribute(k, attrs[k]); });
      return n;
    }

    // Time gridlines every 30 days.
    for (var d = 0; d <= duration; d += 30) {
      svg.appendChild(svgEl("line", {
        x1: x(d), y1: TOP - 2, x2: x(d), y2: H - 20,
        stroke: "#eee", "stroke-width": 1,
      }));
      var lbl = svgEl("text", {
        x: x(d), y: H - 6, "font-size": 10, fill: "#999",
        "text-anchor": "middle",
      });
      lbl.textContent = "day " + d;
      svg.appendChild(lbl);
    }

    var critSet = {};
    data.critical_path.forEach(function (id) { critSet[id] = true; });

    // Edges: faint for all, bold for the critical path.
    links.forEach(function (l) {
      var a = tasks.find(function (t) { return t.id === l.src; });
      var b = tasks.find(function (t) { return t.id === l.dst; });
      if (!a || !b) return;
      var critical = critSet[l.src] && critSet[l.dst];
      var x1 = x(a.ef), y1 = y(a.id) + 9;
      var x2 = x(b.es), y2 = y(b.id) + 9;
      var mid = (x1 + x2) / 2;
      svg.appendChild(svgEl("path", {
        d: "M " + x1 + " " + y1 + " C " + mid + " " + y1 + ", " + mid + " " + y2 + ", " + x2 + " " + y2,
        fill: "none",
        stroke: critical ? "#1a1a1a" : "#cfd8dc",
        "stroke-width": critical ? 2 : 1,
        opacity: critical ? 0.9 : 0.7,
      }));
    });

    // One labeled bar per task.
    tasks.forEach(function (t) {
      var bx = x(t.es), by = y(t.id);
      var bw = Math.max(4, x(t.ef) - x(t.es));
      var rect = svgEl("rect", {
        x: bx, y: by, width: bw, height: 18, rx: 3,
        fill: STATUS_COLOR[t.status] || "#999",
        stroke: t.crit ? "#1a1a1a" : "none",
        "stroke-width": t.crit ? 2 : 0,
        "class": "bar",
      });
      rect.addEventListener("click", function () {
        ask("Tell me about " + t.id);
      });
      var title = svgEl("title", {});
      title.textContent = t.label + " [" + t.id + "] — " + t.status +
        ", " + t.dur + " days, " + t.ps + " to " + t.pf +
        (t.crit ? ", critical path" : ", " + t.tf + " days float");
      rect.appendChild(title);
      svg.appendChild(rect);

      var lab = svgEl("text", {
        x: LABEL_W - 8, y: by + 13, "font-size": 12,
        "text-anchor": "end", "class": "task-label",
      });
      lab.textContent = t.id + "  " + t.label;
      svg.appendChild(lab);
    });

    var chart = document.getElementById("chart");
    chart.innerHTML = "";
    chart.appendChild(svg);
  }

  function renderStats(data) {
    var tasks = data.nodes.filter(function (n) { return n.kind === "task"; });
    var counts = {};
    tasks.forEach(function (t) {
      counts[t.status] = (counts[t.status] || 0) + 1;
    });
    var crit = tasks.filter(function (t) { return t.crit; }).length;
    var stats = document.getElementById("stats");
    stats.innerHTML = "";
    [
      data.project.name,
      "Duration: " + data.project.dur + " days",
      "As of " + data.project.as_of,
      "Tasks: " + tasks.length,
      "Done: " + (counts.done || 0),
      "In progress: " + (counts["in-progress"] || 0),
      "Delayed: " + (counts.delayed || 0),
      "Critical: " + crit,
    ].forEach(function (s) { stats.appendChild(el("span", null, s)); });
  }

  function renderRisks(data) {
    var risks = data.nodes.filter(function (n) { return n.kind === "risk"; });
    var byRisk = {};
    data.links.forEach(function (l) {
      if (l.kind !== "threatens") return;
      (byRisk[l.src] = byRisk[l.src] || []).push(l.dst);
    });
    var ul = document.getElementById("risk-list");
    ul.innerHTML = "";
    risks.forEach(function (r) {
      var li = el("li");
      var b = el("b", null, r.label + " (" + r.impact + " impact)");
      li.appendChild(b);
      li.appendChild(document.createTextNode(
        " — threatens " + (byRisk[r.id] || []).join(", ")));
      ul.appendChild(li);
    });
  }

  // Wire up the ask form and example chips.
  document.getElementById("ask-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var q = document.getElementById("q").value.trim();
    if (q) ask(q);
  });
  var chips = document.getElementById("examples");
  EXAMPLES.forEach(function (q) {
    var b = el("button", null, q);
    b.type = "button";
    b.addEventListener("click", function () { ask(q); });
    chips.appendChild(b);
  });

  // Load the graph and render everything.
  fetch("/api/graph")
    .then(function (r) { return r.json(); })
    .then(function (data) {
      renderStats(data);
      renderChart(data);
      renderRisks(data);
      // Deep-link a question: /?q=Why%20is%20the%20P1%20pier%20shaft%20delayed?
      var q = new URLSearchParams(window.location.search).get("q");
      if (q) ask(q);
    });
})();
