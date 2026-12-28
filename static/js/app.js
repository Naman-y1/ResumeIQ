/**
 * ResumeIQ Frontend Interactivity
 * - Mobile sidebar drawer
 * - Accessible delete confirmation modals
 * - Drag-and-drop resume upload with client-side extension/size checks
 * - Analysis progress overlay
 * - Real backend-driven Chart.js visualizations
 * - Live skill filtering and password feedback
 */

(function () {
  "use strict";

  // 1. Initialize Lucide icons when available
  function initIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  }

  // 2. Mobile workspace sidebar drawer
  function initSidebarDrawer() {
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const sidebar = document.getElementById("workspaceSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    if (!toggleBtn || !sidebar || !backdrop) return;

    function closeSidebar() {
      sidebar.classList.remove("open");
      backdrop.classList.remove("open");
      toggleBtn.setAttribute("aria-expanded", "false");
    }

    function openSidebar() {
      sidebar.classList.add("open");
      backdrop.classList.add("open");
      toggleBtn.setAttribute("aria-expanded", "true");
    }

    toggleBtn.addEventListener("click", function () {
      if (sidebar.classList.contains("open")) {
        closeSidebar();
      } else {
        openSidebar();
      }
    });

    backdrop.addEventListener("click", closeSidebar);
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeSidebar();
    });
  }

  // 3. Auto-dismiss flash toasts
  function initToasts() {
    document.querySelectorAll(".riq-toast").forEach(function (toast) {
      const closeBtn = toast.querySelector("[data-dismiss-toast]");
      if (closeBtn) {
        closeBtn.addEventListener("click", function () {
          toast.remove();
        });
      }
      setTimeout(function () {
        if (toast.isConnected) {
          toast.style.transition = "opacity 220ms ease";
          toast.style.opacity = "0";
          setTimeout(function () {
            toast.remove();
          }, 240);
        }
      }, 6500);
    });
  }

  // 4. Accessible confirmation dialog for destructive forms
  function initConfirmModals() {
    const modalEl = document.getElementById("riqConfirmModal");
    if (!modalEl || !window.bootstrap) return;

    const bsModal = new window.bootstrap.Modal(modalEl);
    const titleEl = document.getElementById("riqConfirmTitle");
    const bodyEl = document.getElementById("riqConfirmBody");
    const confirmBtn = document.getElementById("riqConfirmSubmitBtn");
    let pendingForm = null;

    document.querySelectorAll("form[data-confirm-message]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (form.dataset.confirmed === "true") return;
        event.preventDefault();
        pendingForm = form;
        titleEl.textContent = form.dataset.confirmTitle || "Confirm deletion";
        bodyEl.textContent = form.dataset.confirmMessage;
        confirmBtn.textContent = form.dataset.confirmAction || "Delete";
        bsModal.show();
      });
    });

    confirmBtn.addEventListener("click", function () {
      if (!pendingForm) return;
      pendingForm.dataset.confirmed = "true";
      bsModal.hide();
      pendingForm.submit();
    });
  }

  // 5. Drag-and-drop file upload validation (PDF/DOCX, 5 MB limit)
  function initDropzones() {
    document.querySelectorAll("[data-dropzone]").forEach(function (zone) {
      const input = zone.querySelector('input[type="file"]');
      const fileInfo = zone.querySelector("[data-file-info]");
      const errorBox = zone.querySelector("[data-file-error]");
      const maxBytes = parseInt(zone.dataset.maxBytes || "5242880", 10);
      if (!input) return;

      function formatSize(bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
        return (bytes / (1024 * 1024)).toFixed(2) + " MB";
      }

      function validateAndShow(file) {
        if (errorBox) {
          errorBox.textContent = "";
          errorBox.classList.add("d-none");
        }
        if (!file) {
          if (fileInfo) fileInfo.classList.add("d-none");
          return true;
        }
        const ext = (file.name.split(".").pop() || "").toLowerCase();
        if (ext !== "pdf" && ext !== "docx") {
          if (errorBox) {
            errorBox.textContent = "Unsupported file format. Choose a .pdf or .docx resume.";
            errorBox.classList.remove("d-none");
          }
          input.value = "";
          if (fileInfo) fileInfo.classList.add("d-none");
          return false;
        }
        if (file.size === 0) {
          if (errorBox) {
            errorBox.textContent = "The selected file is empty (0 bytes).";
            errorBox.classList.remove("d-none");
          }
          input.value = "";
          if (fileInfo) fileInfo.classList.add("d-none");
          return false;
        }
        if (file.size > maxBytes) {
          const maxMb = (maxBytes / (1024 * 1024)).toFixed(1).replace(/\.0$/, "");
          if (errorBox) {
            errorBox.textContent = "File exceeds the " + maxMb + " MB upload limit (" + formatSize(file.size) + ").";
            errorBox.classList.remove("d-none");
          }
          input.value = "";
          if (fileInfo) fileInfo.classList.add("d-none");
          return false;
        }
        if (fileInfo) {
          fileInfo.textContent = file.name + " (" + formatSize(file.size) + ")";
          fileInfo.classList.remove("d-none");
        }
        return true;
      }

      zone.addEventListener("click", function (e) {
        if (e.target !== input) {
          input.click();
        }
      });

      zone.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          input.click();
        }
      });

      ["dragenter", "dragover"].forEach(function (evtName) {
        zone.addEventListener(evtName, function (e) {
          e.preventDefault();
          e.stopPropagation();
          zone.classList.add("is-dragover");
        });
      });

      ["dragleave", "drop"].forEach(function (evtName) {
        zone.addEventListener(evtName, function (e) {
          e.preventDefault();
          e.stopPropagation();
          zone.classList.remove("is-dragover");
        });
      });

      zone.addEventListener("drop", function (e) {
        const files = e.dataTransfer && e.dataTransfer.files;
        if (!files || !files.length) return;
        const dt = new DataTransfer();
        dt.items.add(files[0]);
        input.files = dt.files;
        validateAndShow(files[0]);
      });

      input.addEventListener("change", function () {
        validateAndShow(input.files && input.files[0]);
      });
    });
  }

  // 6. Loading button states & analysis progress overlay
  function initLoadingStates() {
    document.querySelectorAll("form[data-loading-form]").forEach(function (form) {
      form.addEventListener("submit", function () {
        if (!form.checkValidity()) return;
        const btn = form.querySelector('button[type="submit"]');
        if (btn) {
          btn.disabled = true;
          const label = btn.dataset.loadingText || "Processing...";
          const spinner = document.createElement("span");
          spinner.className = "spinner-border spinner-border-sm";
          spinner.setAttribute("role", "status");
          spinner.setAttribute("aria-hidden", "true");
          btn.textContent = "";
          btn.appendChild(spinner);
          btn.appendChild(document.createTextNode(" " + label));
        }

        const overlay = document.getElementById("analysisProgressOverlay");
        if (overlay && form.dataset.showAnalysisOverlay === "true") {
          overlay.classList.add("active");
          const steps = overlay.querySelectorAll(".riq-progress-step");
          let idx = 0;
          const timer = setInterval(function () {
            if (idx > 0 && steps[idx - 1]) {
              steps[idx - 1].classList.remove("is-active");
              steps[idx - 1].classList.add("is-done");
            }
            if (steps[idx]) {
              steps[idx].classList.add("is-active");
              idx += 1;
            } else {
              clearInterval(timer);
            }
          }, 420);
        }
      });
    });
  }

  // 7. Job Description live character & word count
  function initJdCounter() {
    const textarea = document.getElementById("job_description");
    const counter = document.getElementById("jdWordCount");
    if (!textarea || !counter) return;

    function updateCount() {
      const val = textarea.value.trim();
      const words = val ? val.split(/\s+/).length : 0;
      counter.textContent = words + " words · " + val.length + " chars";
    }
    textarea.addEventListener("input", updateCount);
    updateCount();
  }

  // 8. Password visibility toggle
  function initPasswordToggles() {
    document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const targetId = btn.getAttribute("data-toggle-password");
        const input = document.getElementById(targetId);
        if (!input) return;
        const isPassword = input.type === "password";
        input.type = isPassword ? "text" : "password";
        btn.setAttribute("aria-label", isPassword ? "Hide password" : "Show password");
        btn.textContent = isPassword ? "Hide" : "Show";
      });
    });
  }

  // 9. Analysis detail live skill filter
  function initSkillFilter() {
    const filterInput = document.getElementById("skillFilterInput");
    if (!filterInput) return;

    filterInput.addEventListener("input", function () {
      const q = filterInput.value.trim().toLowerCase();
      document.querySelectorAll("[data-skill-item]").forEach(function (el) {
        const name = (el.dataset.skillName || "").toLowerCase();
        const cat = (el.dataset.skillCategory || "").toLowerCase();
        const visible = !q || name.includes(q) || cat.includes(q);
        el.classList.toggle("d-none", !visible);
      });
    });
  }

  // 10. Dashboard Charts (Chart.js using real backend JSON)
  function initDashboardCharts() {
    if (!window.Chart) return;
    const dataEl = document.getElementById("dashboard-chart-data");
    if (!dataEl) return;

    let payload;
    try {
      payload = JSON.parse(dataEl.textContent);
    } catch (e) {
      return;
    }

    const monoFont = '"JetBrains Mono", ui-monospace, monospace';
    const sansFont = '"Plus Jakarta Sans", -apple-system, sans-serif';

    const trendCanvas = document.getElementById("scoreTrendChart");
    if (trendCanvas && payload.score_trend && payload.score_trend.overall.length > 0) {
      new window.Chart(trendCanvas, {
        type: "line",
        data: {
          labels: payload.score_trend.labels,
          datasets: [
            {
              label: "Overall match %",
              data: payload.score_trend.overall,
              borderColor: "#4F46E5",
              backgroundColor: "rgba(79, 70, 229, 0.08)",
              borderWidth: 2.25,
              fill: true,
              tension: 0.25,
              pointRadius: 4,
              pointHoverRadius: 6,
              pointBackgroundColor: "#4F46E5",
              pointBorderColor: "#FFFFFF",
              pointBorderWidth: 2,
            },
            {
              label: "Skill alignment %",
              data: payload.score_trend.skill_match,
              borderColor: "#94A3B8",
              borderWidth: 1.5,
              borderDash: [4, 4],
              fill: false,
              tension: 0.25,
              pointRadius: 3,
              pointBackgroundColor: "#64748B",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: {
              position: "top",
              align: "end",
              labels: {
                boxWidth: 10,
                boxHeight: 10,
                usePointStyle: true,
                color: "#475569",
                font: { family: sansFont, size: 12 },
              },
            },
            tooltip: {
              backgroundColor: "#0F172A",
              titleFont: { family: sansFont, size: 12 },
              bodyFont: { family: monoFont, size: 12 },
              padding: 10,
              cornerRadius: 8,
            },
          },
          scales: {
            y: {
              min: 0,
              max: 100,
              ticks: {
                stepSize: 25,
                color: "#64748B",
                font: { family: monoFont, size: 11 },
                callback: function (v) {
                  return v + "%";
                },
              },
              grid: { color: "#E2E8F0" },
              border: { display: false },
            },
            x: {
              ticks: {
                color: "#64748B",
                font: { family: sansFont, size: 11 },
                maxRotation: 0,
              },
              grid: { display: false },
              border: { display: false },
            },
          },
        },
      });
    }
  }

  // 11. Analysis Result Charts (Chart.js using real backend JSON)
  function initAnalysisCharts() {
    if (!window.Chart) return;
    const dataEl = document.getElementById("analysis-chart-data");
    if (!dataEl) return;

    let payload;
    try {
      payload = JSON.parse(dataEl.textContent);
    } catch (e) {
      return;
    }

    const monoFont = '"JetBrains Mono", ui-monospace, monospace';
    const sansFont = '"Plus Jakarta Sans", -apple-system, sans-serif';

    const gaugeCanvas = document.getElementById("analysisGaugeChart");
    if (gaugeCanvas) {
      const score = Math.max(0, Math.min(100, Number(payload.overall_score || 0)));
      const primaryColor = score >= 75 ? "#059669" : score >= 50 ? "#4F46E5" : "#BE123C";

      new window.Chart(gaugeCanvas, {
        type: "doughnut",
        data: {
          labels: ["Alignment score", "Gap"],
          datasets: [
            {
              data: [score, Math.max(0, 100 - score)],
              backgroundColor: [primaryColor, "#E2E8F0"],
              borderWidth: 0,
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "78%",
          plugins: {
            legend: { display: false },
            tooltip: { enabled: false },
          },
        },
      });
    }

    const breakdownCanvas = document.getElementById("componentBreakdownChart");
    if (breakdownCanvas && Array.isArray(payload.components) && payload.components.length > 0) {
      new window.Chart(breakdownCanvas, {
        type: "bar",
        data: {
          labels: payload.components.map(function (c) {
            return c.label + " (" + c.weight_pct + "%)";
          }),
          datasets: [
            {
              label: "Component score (%)",
              data: payload.components.map(function (c) {
                return c.score;
              }),
              backgroundColor: ["#4F46E5", "#6366F1", "#64748B", "#059669"],
              borderRadius: 6,
              barThickness: 22,
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: "#0F172A",
              bodyFont: { family: monoFont, size: 12 },
              callbacks: {
                label: function (ctx) {
                  const comp = payload.components[ctx.dataIndex];
                  return comp.score + "% (" + comp.weighted_points + " pts contributed)";
                },
              },
            },
          },
          scales: {
            x: {
              min: 0,
              max: 100,
              ticks: {
                stepSize: 25,
                color: "#64748B",
                font: { family: monoFont, size: 11 },
                callback: function (v) {
                  return v + "%";
                },
              },
              grid: { color: "#E2E8F0" },
              border: { display: false },
            },
            y: {
              ticks: {
                color: "#0F172A",
                font: { family: sansFont, size: 12, weight: "500" },
              },
              grid: { display: false },
              border: { display: false },
            },
          },
        },
      });
    }
  }

  // 12. Resume Version Comparison Chart (Before vs After)
  function initVersionCompareChart() {
    if (!window.Chart) return;
    const dataEl = document.getElementById("compare-chart-data");
    const canvas = document.getElementById("versionCompareChart");
    if (!dataEl || !canvas) return;

    let payload;
    try {
      payload = JSON.parse(dataEl.textContent);
    } catch (e) {
      return;
    }

    const monoFont = '"JetBrains Mono", ui-monospace, monospace';
    const sansFont = '"Plus Jakarta Sans", -apple-system, sans-serif';

    new window.Chart(canvas, {
      type: "bar",
      data: {
        labels: payload.labels,
        datasets: [
          {
            label: "Before: " + payload.before_label,
            data: payload.before_scores,
            backgroundColor: "#94A3B8",
            borderRadius: 6,
            barPercentage: 0.72,
          },
          {
            label: "After: " + payload.after_label,
            data: payload.after_scores,
            backgroundColor: "#4F46E5",
            borderRadius: 6,
            barPercentage: 0.72,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: "top",
            align: "end",
            labels: {
              boxWidth: 10,
              boxHeight: 10,
              color: "#475569",
              font: { family: sansFont, size: 12 },
            },
          },
          tooltip: {
            backgroundColor: "#0F172A",
            bodyFont: { family: monoFont, size: 12 },
            callbacks: {
              label: function (ctx) {
                return ctx.dataset.label + ": " + ctx.parsed.y + "%";
              },
            },
          },
        },
        scales: {
          y: {
            min: 0,
            max: 100,
            ticks: {
              stepSize: 25,
              color: "#64748B",
              font: { family: monoFont, size: 11 },
              callback: function (v) {
                return v + "%";
              },
            },
            grid: { color: "#E2E8F0" },
            border: { display: false },
          },
          x: {
            ticks: {
              color: "#0F172A",
              font: { family: sansFont, size: 11 },
            },
            grid: { display: false },
            border: { display: false },
          },
        },
      },
    });
  }

  // 13. Bullet-Point Coach copy button
  function initBulletCopyButtons() {
    document.querySelectorAll("[data-copy-target]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const targetId = btn.getAttribute("data-copy-target");
        const field = document.getElementById(targetId);
        if (!field) return;
        const text = field.value || field.textContent || "";
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () {
            const orig = btn.textContent;
            btn.textContent = "Copied";
            setTimeout(function () {
              btn.textContent = orig;
            }, 1500);
          });
        }
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initIcons();
    initSidebarDrawer();
    initToasts();
    initConfirmModals();
    initDropzones();
    initLoadingStates();
    initJdCounter();
    initPasswordToggles();
    initSkillFilter();
    initDashboardCharts();
    initAnalysisCharts();
    initVersionCompareChart();
    initBulletCopyButtons();
  });
})();
