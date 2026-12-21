/**
 * Personal Security Health Dashboard, Live Password Evaluator, HMAC Reuse Detector,
 * and Client-Side Cryptographic Password Generator (window.crypto.getRandomValues).
 */

(function () {
    "use strict";

    const STATIC_DEV_PORTS = new Set(["5500", "5501", "8000", "8080", "3000"]);
    const isLocalStaticServer =
        (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost") &&
        STATIC_DEV_PORTS.has(window.location.port);
    const API_BASE =
        window.location.protocol === "file:" || isLocalStaticServer
            ? "http://127.0.0.1:5000"
            : "";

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

    const loadingSection = document.getElementById("dashboard-loading");
    const contentSection = document.getElementById("dashboard-content");
    const navAdminLink = document.getElementById("nav-admin-link");
    const userPill = document.getElementById("my-user-pill");
    const logoutBtn = document.getElementById("dashboard-logout-btn");

    const scoreEl = document.getElementById("my-score");
    const totalSubEl = document.getElementById("my-total-sub");
    const strongEl = document.getElementById("my-strong");
    const mediumEl = document.getElementById("my-medium");
    const weakEl = document.getElementById("my-weak");
    const reuseBanner = document.getElementById("reuse-summary-alert");

    const auditForm = document.getElementById("audit-form");
    const labelInput = document.getElementById("audit-label");
    const passwordInput = document.getElementById("audit-password");
    const toggleBtn = document.getElementById("audit-toggle-btn");
    const eyeOpen = document.getElementById("audit-eye-open");
    const eyeClosed = document.getElementById("audit-eye-closed");

    const strengthBadge = document.getElementById("audit-strength-badge");
    const strengthFill = document.getElementById("audit-strength-fill");
    const strengthProgressbar = document.getElementById("audit-strength-progressbar");
    const strengthSummary = document.getElementById("audit-strength-summary");
    const checklistItems = document.querySelectorAll("#audit-requirements-list li");
    const suggestionsList = document.getElementById("audit-suggestions-list");

    const generateBtn = document.getElementById("generate-pw-btn");
    const saveBtn = document.getElementById("save-audit-btn");
    const auditFeedback = document.getElementById("audit-feedback");
    const tableBody = document.getElementById("audit-table-body");

    function hasSequentialChars(value) {
        const lower = value.toLowerCase();
        if (lower.length < 4) return false;
        let ascRun = 1;
        let descRun = 1;
        for (let i = 1; i < lower.length; i++) {
            const prev = lower.charCodeAt(i - 1);
            const curr = lower.charCodeAt(i);
            const isAlphaNum = /[a-z0-9]/.test(lower[i - 1]) && /[a-z0-9]/.test(lower[i]);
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
            if (ascRun >= 4 || descRun >= 4) return true;
        }
        return false;
    }

    function hasPredictablePattern(value) {
        const lower = value.toLowerCase();
        if (/(.)\1{2,}/.test(value)) return true;
        if (hasSequentialChars(value)) return true;
        return KEYBOARD_PATTERNS.some((pattern) => lower.includes(pattern));
    }

    function isCommonPassword(value) {
        const lower = value.toLowerCase().trim();
        if (COMMON_PASSWORDS.has(lower)) return true;
        const stripped = lower.replace(/[^a-z]/g, "");
        return stripped.length >= 4 && lower.length < 14 && COMMON_PASSWORDS.has(stripped);
    }

    function evaluatePassword(password) {
        if (!password) return null;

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

        if (classCount === 4) score += 10;
        if (!rules.noPatterns) score -= 25;
        if (!rules.notCommon) score = Math.min(score, 20);
        if (!rules.length) score = Math.min(score, 35);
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
        if (!rules.uppercase) suggestions.push("Add uppercase letters (A–Z).");
        if (!rules.lowercase) suggestions.push("Add lowercase letters (a–z).");
        if (!rules.number) suggestions.push("Include at least one number (0–9).");
        if (!rules.special) suggestions.push("Include special characters such as !, @, #, $, %, or &.");
        if (!rules.notCommon) suggestions.push("Avoid commonly leaked passwords and dictionary words.");
        if (!rules.noPatterns) suggestions.push("Avoid repeated characters (aaa), sequences (1234, abcd), or keyboard walks (qwerty).");

        return { category, score, rules, suggestions };
    }

    function renderAnalysis(result) {
        if (!result) {
            strengthBadge.textContent = "Not Checked";
            strengthBadge.className = "strength-badge badge-idle";
            strengthFill.style.width = "0%";
            strengthFill.className = "meter-fill";
            strengthProgressbar.setAttribute("aria-valuenow", "0");
            strengthSummary.innerHTML =
                "Type or generate a password to see live requirements feedback, then click <strong>Check &amp; Save Audit</strong>.";

            checklistItems.forEach((item) => {
                item.classList.remove("passed", "failed");
                item.querySelector(".check-icon").textContent = "○";
            });
            suggestionsList.innerHTML =
                '<li class="suggestion-muted">Enter a password to view personalized improvement tips.</li>';
            return;
        }

        const labels = { weak: "Weak", medium: "Medium", strong: "Strong" };
        const summaries = {
            weak: "Weak password — vulnerable to guessing or brute-force attacks. Follow the suggestions below.",
            medium: "Medium strength — decent baseline, but adding more length or character variety will make it stronger.",
            strong: "Strong password — meets length, complexity, and unpredictability best practices."
        };

        strengthBadge.textContent = labels[result.category];
        strengthBadge.className = `strength-badge badge-${result.category}`;
        strengthFill.style.width = `${result.score}%`;
        strengthFill.className = `meter-fill meter-${result.category}`;
        strengthProgressbar.setAttribute("aria-valuenow", String(result.score));
        strengthSummary.textContent = summaries[result.category];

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

    function showFeedback(message, isError) {
        auditFeedback.textContent = message;
        auditFeedback.className = `submit-feedback ${isError ? "feedback-error" : "feedback-success"}`;
    }

    function generateStrongPassword(length = 16) {
        const upper = "ABCDEFGHJKLMNPQRSTUVWXYZ";
        const lower = "abcdefghijkmnopqrstuvwxyz";
        const digits = "23456789";
        const symbols = "!@#$%^&*-_+=";
        const all = upper + lower + digits + symbols;

        function randomIndex(max) {
            const arr = new Uint32Array(1);
            const limit = Math.floor(0x100000000 / max) * max;
            do {
                window.crypto.getRandomValues(arr);
            } while (arr[0] >= limit);
            return arr[0] % max;
        }

        const chars = [
            upper[randomIndex(upper.length)],
            lower[randomIndex(lower.length)],
            digits[randomIndex(digits.length)],
            symbols[randomIndex(symbols.length)]
        ];
        while (chars.length < length) {
            chars.push(all[randomIndex(all.length)]);
        }
        for (let i = chars.length - 1; i > 0; i--) {
            const j = randomIndex(i + 1);
            [chars[i], chars[j]] = [chars[j], chars[i]];
        }
        return chars.join("");
    }

    function renderAuditData(data) {
        const s = data.summary;
        scoreEl.textContent = `${s.health_score}%`;
        totalSubEl.textContent = `${s.total} audited ${s.total === 1 ? "account" : "accounts"}`;
        strongEl.textContent = String(s.strong_count);
        mediumEl.textContent = String(s.medium_count);
        weakEl.textContent = String(s.weak_count);

        if (s.reused_count > 0) {
            reuseBanner.textContent =
                `Warning: ${s.reused_count} audited entries share a reused password. Replace duplicated passwords to stay protected against credential stuffing.`;
            reuseBanner.classList.remove("hidden");
        } else {
            reuseBanner.classList.add("hidden");
        }

        if (!data.items || data.items.length === 0) {
            tableBody.innerHTML =
                '<tr><td colspan="5" class="table-empty">No audited accounts yet. Add an account label and password above to start tracking.</td></tr>';
            return;
        }

        tableBody.innerHTML = "";
        data.items.forEach((item) => {
            const tr = document.createElement("tr");

            const labelTd = document.createElement("td");
            const strongLabel = document.createElement("strong");
            strongLabel.textContent = item.label;
            labelTd.appendChild(strongLabel);

            const strengthTd = document.createElement("td");
            const badge = document.createElement("span");
            badge.className = `strength-badge badge-${item.category}`;
            badge.textContent = item.category;
            strengthTd.appendChild(badge);

            const reuseTd = document.createElement("td");
            const reusePill = document.createElement("span");
            if (item.is_reused) {
                reusePill.className = "status-pill pill-reused";
                reusePill.textContent = `Reused (${item.reused_with.join(", ")})`;
            } else {
                reusePill.className = "status-pill pill-unique";
                reusePill.textContent = "Unique";
            }
            reuseTd.appendChild(reusePill);

            const dateTd = document.createElement("td");
            dateTd.textContent = (item.checked_at || "").replace("T", " ").slice(0, 19);

            const actionTd = document.createElement("td");
            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "delete-row-btn";
            delBtn.textContent = "Delete";
            delBtn.addEventListener("click", () => deleteAuditEntry(item.id));
            actionTd.appendChild(delBtn);

            tr.appendChild(labelTd);
            tr.appendChild(strengthTd);
            tr.appendChild(reuseTd);
            tr.appendChild(dateTd);
            tr.appendChild(actionTd);
            tableBody.appendChild(tr);
        });
    }

    async function loadAuditDashboard() {
        const res = await fetch(`${API_BASE}/api/my/audit`, { credentials: "same-origin" });
        if (res.status === 401) {
            window.location.replace("login.html");
            return;
        }
        if (!res.ok) {
            tableBody.innerHTML =
                '<tr><td colspan="5" class="table-empty">Unable to load audit records.</td></tr>';
            return;
        }
        const data = await res.json();
        renderAuditData(data);
    }

    async function deleteAuditEntry(id) {
        const res = await fetch(`${API_BASE}/api/my/audit/${id}`, {
            method: "DELETE",
            credentials: "same-origin"
        });
        if (res.ok) {
            await loadAuditDashboard();
        }
    }

    passwordInput.addEventListener("input", () => {
        renderAnalysis(evaluatePassword(passwordInput.value));
        auditFeedback.classList.add("hidden");
    });

    toggleBtn.addEventListener("click", () => {
        const isHidden = passwordInput.type === "password";
        passwordInput.type = isHidden ? "text" : "password";
        toggleBtn.setAttribute("aria-pressed", String(isHidden));
        eyeOpen.classList.toggle("hidden", isHidden);
        eyeClosed.classList.toggle("hidden", !isHidden);
    });

    generateBtn.addEventListener("click", () => {
        const generated = generateStrongPassword(16);
        passwordInput.value = generated;
        passwordInput.type = "text";
        toggleBtn.setAttribute("aria-pressed", "true");
        eyeOpen.classList.add("hidden");
        eyeClosed.classList.remove("hidden");
        renderAnalysis(evaluatePassword(generated));
        showFeedback("Generated a 16-character strong password using Web Crypto API.", false);
    });

    auditForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const label = labelInput.value.trim();
        const password = passwordInput.value;
        const result = evaluatePassword(password);

        if (!label) {
            showFeedback("Please enter an account label (e.g., Gmail).", true);
            labelInput.focus();
            return;
        }
        if (!result) {
            showFeedback("Please enter or generate a password to check.", true);
            passwordInput.focus();
            return;
        }

        renderAnalysis(result);
        saveBtn.disabled = true;
        saveBtn.textContent = "Checking...";

        try {
            const res = await fetch(`${API_BASE}/api/my/audit`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({ label, category: result.category, password })
            });
            const data = await res.json();
            if (!res.ok) {
                throw new Error(data.error || "Failed to save audit.");
            }

            if (data.is_reused) {
                showFeedback(
                    `Saved "${label}" (${result.category}), WARNING: This password matches ${data.reused_with.join(", ")}!`,
                    true
                );
            } else {
                showFeedback(
                    `Saved "${label}" (${result.category}) — password is unique across your accounts.`,
                    false
                );
            }
            auditForm.reset();
            renderAnalysis(null);
            await loadAuditDashboard();
        } catch (err) {
            showFeedback(err.message, true);
        } finally {
            saveBtn.disabled = false;
            saveBtn.textContent = "Check & Save Audit";
        }
    });

    logoutBtn.addEventListener("click", async () => {
        logoutBtn.disabled = true;
        try {
            await fetch(`${API_BASE}/api/auth/logout`, {
                method: "POST",
                credentials: "same-origin"
            });
        } finally {
            window.location.replace("login.html");
        }
    });

    fetch(`${API_BASE}/api/auth/me`, { credentials: "same-origin" })
        .then((res) => res.json())
        .then((data) => {
            if (!data.authenticated || !data.user) {
                window.location.replace("login.html");
                return;
            }
            userPill.textContent = `${data.user.username} (${data.user.role})`;
            if (data.user.role === "admin") {
                userPill.className = "role-badge role-admin";
                navAdminLink.classList.remove("hidden");
            }
            loadingSection.classList.add("hidden");
            contentSection.classList.remove("hidden");
            loadAuditDashboard();
        })
        .catch(() => {
            window.location.replace("login.html");
        });
})();
