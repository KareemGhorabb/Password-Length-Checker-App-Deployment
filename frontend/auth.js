/**
 * SecureCheck Authentication & Admin Guard Frontend Script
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

    function showAuthFeedback(element, message, isError) {
        if (!element) return;
        element.textContent = message;
        element.className = `submit-feedback ${isError ? "feedback-error" : "feedback-success"}`;
    }

    async function fetchSession() {
        const response = await fetch(`${API_BASE}/api/auth/me`, {
            credentials: "same-origin"
        });
        if (!response.ok) {
            return { authenticated: false, user: null };
        }
        return response.json();
    }

    async function performLogout() {
        const response = await fetch(`${API_BASE}/api/auth/logout`, {
            method: "POST",
            credentials: "same-origin"
        });
        return response.json();
    }

    // Register page
    const registerForm = document.getElementById("register-form");
    if (registerForm) {
        const usernameInput = document.getElementById("register-username");
        const passwordInput = document.getElementById("register-password");
        const confirmInput = document.getElementById("register-confirm");
        const registerBtn = document.getElementById("register-btn");
        const feedback = document.getElementById("register-feedback");

        registerForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const username = usernameInput.value.trim();
            const password = passwordInput.value;
            const confirm = confirmInput.value;

            if (username.length < 3) {
                showAuthFeedback(feedback, "Username must be at least 3 characters.", true);
                return;
            }
            if (password.length < 6) {
                showAuthFeedback(feedback, "Password must be at least 6 characters.", true);
                return;
            }
            if (password !== confirm) {
                showAuthFeedback(feedback, "Passwords do not match.", true);
                return;
            }

            registerBtn.disabled = true;
            registerBtn.textContent = "Creating Account...";

            try {
                const response = await fetch(`${API_BASE}/api/auth/register`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({ username, password })
                });
                const data = await response.json();
                if (!response.ok) {
                    throw new Error(data.error || "Registration failed.");
                }
                showAuthFeedback(feedback, "Account created! You can now log in.", false);
                registerForm.reset();
            } catch (err) {
                showAuthFeedback(feedback, err.message, true);
            } finally {
                registerBtn.disabled = false;
                registerBtn.textContent = "Create Account";
            }
        });
    }

    // Login / Logout page
    const loginForm = document.getElementById("login-form");
    const loginSection = document.getElementById("login-section");
    const sessionSection = document.getElementById("session-section");

    if (loginForm && loginSection && sessionSection) {
        const usernameInput = document.getElementById("login-username");
        const passwordInput = document.getElementById("login-password");
        const loginBtn = document.getElementById("login-btn");
        const loginFeedback = document.getElementById("login-feedback");
        const logoutBtn = document.getElementById("logout-btn");
        const logoutFeedback = document.getElementById("logout-feedback");
        const sessionUsername = document.getElementById("session-username");
        const sessionRole = document.getElementById("session-role");
        const adminDashboardLink = document.getElementById("admin-dashboard-link");

        function showLoggedInState(user) {
            loginSection.classList.add("hidden");
            sessionSection.classList.remove("hidden");
            sessionUsername.textContent = user.username;
            sessionRole.textContent = user.role;
            sessionRole.className = `role-badge ${user.role === "admin" ? "role-admin" : "role-user"}`;
            adminDashboardLink.classList.toggle("hidden", user.role !== "admin");
        }

        function showLoggedOutState() {
            sessionSection.classList.add("hidden");
            loginSection.classList.remove("hidden");
            adminDashboardLink.classList.add("hidden");
        }

        fetchSession()
            .then((data) => {
                if (data.authenticated && data.user) {
                    showLoggedInState(data.user);
                } else {
                    showLoggedOutState();
                }
            })
            .catch(() => {
                showLoggedOutState();
            });

        loginForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const username = usernameInput.value.trim();
            const password = passwordInput.value;

            if (!username || !password) {
                showAuthFeedback(loginFeedback, "Please enter both username and password.", true);
                return;
            }

            loginBtn.disabled = true;
            loginBtn.textContent = "Logging in...";

            try {
                const response = await fetch(`${API_BASE}/api/auth/login`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({ username, password })
                });
                const data = await response.json();
                if (!response.ok) {
                    throw new Error(data.error || "Login failed.");
                }
                if (data.user.role === "admin") {
                    window.location.href = "admin.html";
                    return;
                }
                window.location.href = "dashboard.html";
                return;
            } catch (err) {
                showAuthFeedback(loginFeedback, err.message, true);
            } finally {
                loginBtn.disabled = false;
                loginBtn.textContent = "Log In";
            }
        });

        logoutBtn.addEventListener("click", async () => {
            logoutBtn.disabled = true;
            try {
                await performLogout();
                logoutFeedback.classList.add("hidden");
                showLoggedOutState();
                showAuthFeedback(loginFeedback, "You have been logged out.", false);
            } catch (_err) {
                showAuthFeedback(logoutFeedback, "Unable to log out right now.", true);
            } finally {
                logoutBtn.disabled = false;
            }
        });

        const changePwForm = document.getElementById("change-pw-form");
        if (changePwForm) {
            const currentPwInput = document.getElementById("current-password");
            const newPwInput = document.getElementById("new-password");
            const confirmNewPwInput = document.getElementById("confirm-new-password");
            const changePwBtn = document.getElementById("change-pw-btn");
            const changePwFeedback = document.getElementById("change-pw-feedback");

            changePwForm.addEventListener("submit", async (event) => {
                event.preventDefault();
                const currentPassword = currentPwInput.value;
                const newPassword = newPwInput.value;
                const confirmNew = confirmNewPwInput.value;

                if (!currentPassword) {
                    showAuthFeedback(changePwFeedback, "Current password is required.", true);
                    return;
                }
                if (newPassword.length < 6) {
                    showAuthFeedback(changePwFeedback, "New password must be at least 6 characters.", true);
                    return;
                }
                if (newPassword !== confirmNew) {
                    showAuthFeedback(changePwFeedback, "New passwords do not match.", true);
                    return;
                }

                changePwBtn.disabled = true;
                changePwBtn.textContent = "Updating...";

                try {
                    const response = await fetch(`${API_BASE}/api/auth/change-password`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        credentials: "same-origin",
                        body: JSON.stringify({
                            current_password: currentPassword,
                            new_password: newPassword
                        })
                    });
                    const data = await response.json();
                    if (!response.ok) {
                        throw new Error(data.error || "Unable to change password.");
                    }
                    changePwForm.reset();
                    showAuthFeedback(changePwFeedback, "Password updated successfully.", false);
                } catch (err) {
                    showAuthFeedback(changePwFeedback, err.message, true);
                } finally {
                    changePwBtn.disabled = false;
                    changePwBtn.textContent = "Update Password";
                }
            });
        }
    }

    // Admin dashboard page guard
    const adminDashboard = document.getElementById("admin-dashboard");
    const adminLoading = document.getElementById("admin-loading");
    const adminDenied = document.getElementById("admin-denied");
    const adminLogoutBtn = document.getElementById("admin-logout-btn");

    if (adminDashboard && adminLoading && adminDenied) {
        fetchSession()
            .then((data) => {
                if (!data.authenticated || !data.user) {
                    window.location.replace("login.html");
                    return;
                }
                adminLoading.classList.add("hidden");
                if (data.user.role !== "admin") {
                    adminDenied.classList.remove("hidden");
                    return;
                }
                adminDashboard.classList.remove("hidden");
                window.dispatchEvent(new Event("resize"));
            })
            .catch(() => {
                window.location.replace("login.html");
            });

        if (adminLogoutBtn) {
            adminLogoutBtn.addEventListener("click", async () => {
                adminLogoutBtn.disabled = true;
                try {
                    await performLogout();
                } finally {
                    window.location.replace("login.html");
                }
            });
        }
    }
})();
