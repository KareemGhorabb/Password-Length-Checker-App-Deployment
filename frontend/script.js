/**
 * SecureCheck Frontend Application
 *
 * Security design:
 *  - Password strength evaluation runs live inside the browser.
 *  - On submit, the password and category are sent to the backend where the
 *    password is cryptographically hashed before storage (plaintext is never stored).
 *  - Passwords are NEVER saved to localStorage or sessionStorage.
 *  - Passwords are NEVER printed to console logs.
 */

(function () {
    "use strict";

    // When served by Flask, Nginx, Docker, or Kubernetes, use relative /api paths.
    // Fallback to http://127.0.0.1:5000 when opened directly via file:// or a static dev server (e.g. Live Server).
    const STATIC_DEV_PORTS = new Set(["5500", "5501", "8000", "8080", "3000"]);
    const isLocalStaticServer =
        (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost") &&
        STATIC_DEV_PORTS.has(window.location.port);
    const API_BASE =
        window.location.protocol === "file:" || isLocalStaticServer
            ? "http://127.0.0.1:5000"
            : "";

    // Curated dictionary of common passwords for client-side checking
    const COMMON_PASSWORDS = new Set([
        "password", "password1", "password123", "123456", "12345678",
        "123456789", "1234567890", "12345", "1234", "qwerty", "qwerty123",
        "abc123", "111111", "123123", "admin", "admin123", "letmein",
        "welcome", "monkey", "dragon", "baseball", "football", "iloveyou",
        "trustno1", "sunshine", "princess", "master", "shadow", "ashley",
        "passw0rd", "p@ssword", "p@ssw0rd", "root", "toor", "guest",
        "default", "changeme", "secret", "test1234", "qwertyuiop",
        "asdfghjkl", "zxcvbnm", "000000", "654321", "superman", "batman"
    ]);

    const KEYBOARD_PATTERNS = [
        "qwerty", "qwert", "werty", "asdfg", "zxcvb", "qazwsx",
        "1qaz2wsx", "1q2w3e4r", "zaq12wsx", "poiuy", "lkjhg", "mnbvc"
    ];

    // DOM Elements
    const form = document.getElementById("password-form");
    const passwordInput = document.getElementById("password-input");
    const toggleBtn = document.getElementById("toggle-visibility-btn");
    const eyeOpenIcon = document.getElementById("eye-open-icon");
    const eyeClosedIcon = document.getElementById("eye-closed-icon");
    const checkBtn = document.getElementById("check-btn");

    const strengthBadge = document.getElementById("strength-badge");
    const strengthFill = document.getElementById("strength-fill");
    const strengthProgressbar = document.getElementById("strength-progressbar");
    const strengthSummary = document.getElementById("strength-summary");
    const submitFeedback = document.getElementById("submit-feedback");
    const payloadPreview = document.getElementById("payload-preview");

    const checklistItems = document.querySelectorAll("#requirements-list li");
    const suggestionsList = document.getElementById("suggestions-list");

    const apiStatusBadge = document.getElementById("api-status-badge");
    const apiStatusText = document.getElementById("api-status-text");
    const refreshStatsBtn = document.getElementById("refresh-stats-btn");

    const statTotal = document.getElementById("stat-total");
    const statWeak = document.getElementById("stat-weak");
    const statMedium = document.getElementById("stat-medium");
    const statStrong = document.getElementById("stat-strong");
    const statWeakPct = document.getElementById("stat-weak-pct");
    const statMediumPct = document.getElementById("stat-medium-pct");
    const statStrongPct = document.getElementById("stat-strong-pct");
    const dailyTableBody = document.getElementById("daily-table-body");

    const chartCanvas = document.getElementById("daily-stats-chart");
    const chartTooltip = document.getElementById("chart-tooltip");
    const chartEmptyState = document.getElementById("chart-empty-state");

    const hasCheckerUI = Boolean(form && passwordInput && toggleBtn && checkBtn);
    const hasDashboardUI = Boolean(statTotal && dailyTableBody && chartCanvas);

    let chartBarsMeta = [];
    let lastDailyChartData = null;

    /**
     * Check whether a password contains sequential characters (e.g., 1234, abcd, 9876).
     */
    function hasSequentialChars(value) {
        const lower = value.toLowerCase();
        if (lower.length < 4) return false;

        let ascRun = 1;
        let descRun = 1;

        for (let i = 1; i < lower.length; i++) {
            const prev = lower.charCodeAt(i - 1);
            const curr = lower.charCodeAt(i);
            const isAlphaNum =
                (/[a-z0-9]/.test(lower[i - 1])) && (/[a-z0-9]/.test(lower[i]));

            if (isAlphaNum && curr === prev + 1) {
                ascRun += 1;
                descRun = 1;
            } else if (isAlphaNum && curr === prev - 1) {
                descRun += 1;
                ascRun = 1;
            } else {
                ascRun = 1;
                descRun = 1;
            }

            if (ascRun >= 4 || descRun >= 4) {
                return true;
            }
        }
        return false;
    }

    /**
     * Detect predictable patterns: repeated characters, sequences, keyboard walks.
     */
    function hasPredictablePattern(value) {
        const lower = value.toLowerCase();

        // 3 or more identical consecutive characters (e.g., "aaa", "111")
        if (/(.)\1{2,}/.test(value)) {
            return true;
        }

        if (hasSequentialChars(value)) {
            return true;
        }

        for (const pattern of KEYBOARD_PATTERNS) {
            if (lower.includes(pattern)) {
                return true;
            }
        }

        return false;
    }

    /**
     * Check if the password matches known common passwords or trivial variants.
     */
    function isCommonPassword(value) {
        const lower = value.toLowerCase().trim();
        if (COMMON_PASSWORDS.has(lower)) {
            return true;
        }

        // Catch simple appended digits/symbols like "password2024!"
        const stripped = lower.replace(/[^a-z]/g, "");
        if (stripped.length >= 4 && lower.length < 14 && COMMON_PASSWORDS.has(stripped)) {
            return true;
        }

        return false;
    }

    /**
     * Evaluate password strength strictly on the client side.
     * Returns only metadata, never storing or logging the input string.
     */
    function evaluatePassword(password) {
        if (!password) {
            return null;
        }

        const rules = {
            length: password.length >= 8,
            uppercase: /[A-Z]/.test(password),
            lowercase: /[a-z]/.test(password),
            number: /[0-9]/.test(password),
            special: /[^A-Za-z0-9]/.test(password),
            notCommon: !isCommonPassword(password),
            noPatterns: !hasPredictablePattern(password)
        };

        let score = 0;
        if (password.length >= 8) score += 20;
        if (password.length >= 12) score += 15;
        if (password.length >= 16) score += 10;
        if (rules.uppercase) score += 15;
        if (rules.lowercase) score += 15;
        if (rules.number) score += 15;
        if (rules.special) score += 15;

        const classCount = [
            rules.uppercase,
            rules.lowercase,
            rules.number,
            rules.special
        ].filter(Boolean).length;

        if (classCount === 4) {
            score += 10;
        }

        if (!rules.noPatterns) {
            score -= 25;
        }

        if (!rules.notCommon) {
            score = Math.min(score, 20);
        }

        if (!rules.length) {
            score = Math.min(score, 35);
        }

        score = Math.max(0, Math.min(100, score));

        let category = "weak";
        if (!rules.notCommon || !rules.length || score < 50) {
            category = "weak";
        } else if (score >= 80 && classCount === 4 && rules.noPatterns && password.length >= 10) {
            category = "strong";
        } else if (score >= 85 && classCount >= 3 && rules.noPatterns && password.length >= 12) {
            category = "strong";
        } else {
            category = "medium";
        }

        const suggestions = [];
        if (password.length < 12) {
            suggestions.push(
                password.length < 8
                    ? "Increase length to at least 8 characters (12+ is ideal)."
                    : "Use 12 or more characters to make brute-force attacks much harder."
            );
        }
        if (!rules.uppercase) {
            suggestions.push("Add uppercase letters (A–Z).");
        }
        if (!rules.lowercase) {
            suggestions.push("Add lowercase letters (a–z).");
        }
        if (!rules.number) {
            suggestions.push("Include at least one number (0–9).");
        }
        if (!rules.special) {
            suggestions.push("Include special characters such as !, @, #, $, %, or &.");
        }
        if (!rules.notCommon) {
            suggestions.push("Avoid commonly leaked passwords and dictionary words.");
        }
        if (!rules.noPatterns) {
            suggestions.push("Avoid repeated characters (aaa), sequences (1234, abcd), or keyboard walks (qwerty).");
        }

        return {
            category,
            score,
            rules,
            suggestions
        };
    }

    /**
     * Render the client-side strength analysis into the UI.
     */
    function renderAnalysis(result) {
        if (!result) {
            strengthBadge.textContent = "Not Checked";
            strengthBadge.className = "strength-badge badge-idle";
            strengthFill.style.width = "0%";
            strengthFill.className = "meter-fill";
            strengthProgressbar.setAttribute("aria-valuenow", "0");
            strengthSummary.innerHTML =
                "Type a password to see live requirements feedback, then click <strong>Check Password</strong> to record the strength category and hashed password.";
            if (payloadPreview) {
                payloadPreview.textContent = '{"category": "..."}';
            }

            checklistItems.forEach((item) => {
                item.classList.remove("passed", "failed");
                item.querySelector(".check-icon").textContent = "○";
            });

            suggestionsList.innerHTML =
                '<li class="suggestion-muted">Enter a password to view personalized improvement tips.</li>';
            return;
        }

        const labelMap = {
            weak: "Weak",
            medium: "Medium",
            strong: "Strong"
        };

        const summaryMap = {
            weak: "Weak password — vulnerable to guessing or brute-force attacks. Follow the suggestions below.",
            medium: "Medium strength — decent baseline, but adding more length or character variety will make it stronger.",
            strong: "Strong password — meets length, complexity, and unpredictability best practices."
        };

        strengthBadge.textContent = labelMap[result.category];
        strengthBadge.className = `strength-badge badge-${result.category}`;
        strengthFill.style.width = `${result.score}%`;
        strengthFill.className = `meter-fill meter-${result.category}`;
        strengthProgressbar.setAttribute("aria-valuenow", String(result.score));
        strengthSummary.textContent = summaryMap[result.category];


         if (payloadPreview) {
            payloadPreview.textContent = JSON.stringify({
                category: result.category
            });
        }

        checklistItems.forEach((item) => {
            const ruleKey = item.getAttribute("data-rule");
            const passed = Boolean(result.rules[ruleKey]);
            item.classList.toggle("passed", passed);
            item.classList.toggle("failed", !passed);
            item.querySelector(".check-icon").textContent = passed ? "✓" : "✕";
        });

        suggestionsList.innerHTML = "";
        if (result.suggestions.length === 0) {
            const li = document.createElement("li");
            li.className = "suggestion-ok";
            li.textContent = "Great job! Your password follows all recommended security practices.";
            suggestionsList.appendChild(li);
        } else {
            result.suggestions.forEach((tip) => {
                const li = document.createElement("li");
                li.textContent = tip;
                suggestionsList.appendChild(li);
            });
        }
    }

    function showFeedback(message, isError = false) {
        submitFeedback.textContent = message;
        submitFeedback.className = `submit-feedback ${isError ? "feedback-error" : "feedback-success"}`;
    }

    /**
     * Check backend /api/health status.
     */
    async function checkApiHealth() {
        try {
            const response = await fetch(`${API_BASE}/api/health`);
            const data = await response.json();
            if (response.ok && data.status === "ok") {
                apiStatusBadge.className = "api-badge api-online";
                apiStatusText.textContent = "API & MySQL Connected";
            } else {
                apiStatusBadge.className = "api-badge api-offline";
                apiStatusText.textContent = "API Degraded (DB Offline)";
            }
        } catch (_err) {
            apiStatusBadge.className = "api-badge api-offline";
            apiStatusText.textContent = "API Unreachable";
        }
    }

    /**
     * Send the strength category and password to POST /api/checks (hashed server-side).
     */
    async function submitCheckCategory(category, password) {
        checkBtn.disabled = true;
        checkBtn.textContent = "Saving...";

        try {
            const response = await fetch(`${API_BASE}/api/checks`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({ category, password })
            });

            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || "Failed to record check.");
            }

            showFeedback(
                `Recorded "${data.category}" check for ${data.stat_date} (password hashed in database).`,
                false
            );
            if (hasDashboardUI) {
                await refreshDashboard();
            }
        } catch (err) {
            showFeedback(
                `Could not save statistics: ${err.message}`,
                true
            );
        } finally {
            checkBtn.disabled = false;
            checkBtn.textContent = "Check Password";
        }
    }

    /**
     * Fetch overall totals + daily table and chart series from backend.
     */
    async function refreshDashboard() {
        try {
            const [statsRes, dailyRes] = await Promise.all([
                fetch(`${API_BASE}/api/stats`),
                fetch(`${API_BASE}/api/stats/daily?days=14`)
            ]);

            if (!statsRes.ok || !dailyRes.ok) {
                throw new Error("Backend returned an error status.");
            }

            const statsData = await statsRes.json();
            const dailyData = await dailyRes.json();

            renderKpis(statsData.totals);
            renderDailyTable(statsData.daily);
            lastDailyChartData = dailyData;
            renderDailyChart(dailyData);
        } catch (_err) {
            dailyTableBody.innerHTML =
                '<tr><td colspan="5" class="table-empty">Unable to load statistics from backend API.</td></tr>';
        }
    }

    function formatPct(part, total) {
        if (!total) return "0% of total";
        return `${Math.round((part / total) * 100)}% of total`;
    }

    function renderKpis(totals) {
        const total = totals.total_checks || 0;
        const weak = totals.weak_count || 0;
        const medium = totals.medium_count || 0;
        const strong = totals.strong_count || 0;

        statTotal.textContent = total.toLocaleString();
        statWeak.textContent = weak.toLocaleString();
        statMedium.textContent = medium.toLocaleString();
        statStrong.textContent = strong.toLocaleString();

        statWeakPct.textContent = formatPct(weak, total);
        statMediumPct.textContent = formatPct(medium, total);
        statStrongPct.textContent = formatPct(strong, total);
    }

    function renderDailyTable(records) {
        if (!records || records.length === 0) {
            dailyTableBody.innerHTML =
                '<tr><td colspan="5" class="table-empty">No daily records yet.</td></tr>';
            return;
        }

        dailyTableBody.innerHTML = "";
        records.forEach((row) => {
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>${row.stat_date}</td>
                <td>${row.weak_count}</td>
                <td>${row.medium_count}</td>
                <td>${row.strong_count}</td>
                <td><strong>${row.total_checks}</strong></td>
            `;
            dailyTableBody.appendChild(tr);
        });
    }

    /**
     * Draw a lightweight, zero-dependency stacked bar chart on HTML5 Canvas.
     */
    function renderDailyChart(dailyData) {
        chartBarsMeta = [];
        const labels = dailyData?.labels || [];

        if (labels.length === 0) {
            chartEmptyState.classList.remove("hidden");
            const ctx = chartCanvas.getContext("2d");
            ctx.clearRect(0, 0, chartCanvas.width, chartCanvas.height);
            return;
        }

        chartEmptyState.classList.add("hidden");

        const dpr = window.devicePixelRatio || 1;
        const rect = chartCanvas.parentElement.getBoundingClientRect();
        const width = Math.max(300, Math.floor(rect.width));
        const height = Math.max(200, Math.floor(rect.height));

        chartCanvas.width = width * dpr;
        chartCanvas.height = height * dpr;

        const ctx = chartCanvas.getContext("2d");
        ctx.scale(dpr, dpr);
        ctx.clearRect(0, 0, width, height);

        const pad = { top: 16, right: 16, bottom: 34, left: 42 };
        const plotW = width - pad.left - pad.right;
        const plotH = height - pad.top - pad.bottom;

        const weakArr = dailyData.series.weak;
        const medArr = dailyData.series.medium;
        const strongArr = dailyData.series.strong;
        const totalArr = dailyData.series.total;

        const maxTotal = Math.max(4, ...totalArr);
        const yTicks = 4;

        // Gridlines and Y labels
        ctx.font = "11px sans-serif";
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";

        for (let i = 0; i <= yTicks; i++) {
            const val = Math.round((maxTotal / yTicks) * i);
            const y = pad.top + plotH - (plotH * i) / yTicks;

            ctx.strokeStyle = "#1e293b";
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(pad.left, y);
            ctx.lineTo(width - pad.right, y);
            ctx.stroke();

            ctx.fillStyle = "#94a3b8";
            ctx.fillText(String(val), pad.left - 8, y);
        }

        const count = labels.length;
        const slotW = plotW / count;
        const barW = Math.min(44, Math.max(12, slotW * 0.56));

        for (let i = 0; i < count; i++) {
            const x = pad.left + slotW * i + (slotW - barW) / 2;
            const weak = weakArr[i] || 0;
            const med = medArr[i] || 0;
            const strong = strongArr[i] || 0;
            const total = totalArr[i] || 0;

            let currentY = pad.top + plotH;

            const segments = [
                { val: weak, color: "#ef4444" },
                { val: med, color: "#f59e0b" },
                { val: strong, color: "#10b981" }
            ];

            segments.forEach((seg) => {
                if (seg.val <= 0) return;
                const segH = (seg.val / maxTotal) * plotH;
                currentY -= segH;
                ctx.fillStyle = seg.color;
                ctx.fillRect(x, currentY, barW, segH);
            });

            // X-axis date label (MM-DD)
            ctx.fillStyle = "#94a3b8";
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            const shortLabel = labels[i].slice(5);
            if (count <= 10 || i % Math.ceil(count / 8) === 0 || i === count - 1) {
                ctx.fillText(shortLabel, x + barW / 2, pad.top + plotH + 8);
            }

            chartBarsMeta.push({
                x,
                y: pad.top,
                w: barW,
                h: plotH,
                date: labels[i],
                weak,
                med,
                strong,
                total
            });
        }
    }

    // Event Listeners
    if (hasCheckerUI) {
        passwordInput.addEventListener("input", () => {
            const result = evaluatePassword(passwordInput.value);
            renderAnalysis(result);
            submitFeedback.classList.add("hidden");
        });

        toggleBtn.addEventListener("click", () => {
            const isHidden = passwordInput.type === "password";
            passwordInput.type = isHidden ? "text" : "password";
            toggleBtn.setAttribute("aria-pressed", String(isHidden));
            toggleBtn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
            eyeOpenIcon.classList.toggle("hidden", isHidden);
            eyeClosedIcon.classList.toggle("hidden", !isHidden);
        });

        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const result = evaluatePassword(passwordInput.value);
            if (!result) {
                showFeedback("Please enter a password before checking.", true);
                passwordInput.focus();
                return;
            }
            renderAnalysis(result);
            await submitCheckCategory(result.category, passwordInput.value);
        });
    }

    if (hasDashboardUI) {
        if (refreshStatsBtn) {
            refreshStatsBtn.addEventListener("click", () => {
                checkApiHealth();
                refreshDashboard();
            });
        }

        chartCanvas.addEventListener("mousemove", (event) => {
            if (chartBarsMeta.length === 0) return;
            const rect = chartCanvas.getBoundingClientRect();
            const mouseX = event.clientX - rect.left;

            const bar = chartBarsMeta.find((b) => mouseX >= b.x && mouseX <= b.x + b.w);
            if (!bar) {
                chartTooltip.classList.add("hidden");
                return;
            }

            chartTooltip.innerHTML = `
                <strong>${bar.date}</strong><br>
                Weak: ${bar.weak} &bull; Medium: ${bar.med} &bull; Strong: ${bar.strong}<br>
                Total: <strong>${bar.total}</strong>
            `;
            chartTooltip.classList.remove("hidden");
            const tipX = Math.min(rect.width - 170, Math.max(8, bar.x + bar.w / 2 - 70));
            chartTooltip.style.left = `${tipX}px`;
            chartTooltip.style.top = "10px";
        });

        chartCanvas.addEventListener("mouseleave", () => {
            chartTooltip.classList.add("hidden");
        });

        window.addEventListener("resize", () => {
            if (lastDailyChartData) {
                renderDailyChart(lastDailyChartData);
            }
        });
    }

    // Initial load
    checkApiHealth();
    if (hasDashboardUI) {
        refreshDashboard();
    }
})();
