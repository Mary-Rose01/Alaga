/**
 * ALAGA - Senior Citizen Health Intelligence Platform
 * Vanilla JavaScript Front-End Interactions
 */

document.addEventListener('DOMContentLoaded', () => {
    initSidebar();
    initPopovers();
    initAlertDismiss();
    initPasswordToggles();
    initRegistrationValidation();
    initFormSubmissionSpinners();
    initBfcacheReload();
});

/**
 * Reload pages restored from browser back/forward cache so CSRF tokens
 * and auth state are never stale after switching accounts.
 */
function initBfcacheReload() {
    window.addEventListener('pageshow', (event) => {
        if (event.persisted) {
            window.location.reload();
        }
    });
}

/**
 * 1. Password Visibility Toggle (SVG Eye / Eye-Off, no emojis)
 */
function initPasswordToggles() {
    const toggles = document.querySelectorAll('.password-toggle');

    toggles.forEach(toggle => {
        toggle.addEventListener('click', (e) => {
            e.preventDefault();
            const targetId = toggle.getAttribute('data-target');
            const targetInput = document.getElementById(targetId);

            if (targetInput) {
                const showPlain = targetInput.getAttribute('type') === 'password';
                targetInput.setAttribute('type', showPlain ? 'text' : 'password');
                const eye = toggle.querySelector('.icon-eye');
                const eyeOff = toggle.querySelector('.icon-eye-off');
                if (eye && eyeOff) {
                    eye.hidden = showPlain;
                    eyeOff.hidden = !showPlain;
                }
                toggle.setAttribute('aria-label', showPlain ? 'Hide password' : 'Show password');
                toggle.setAttribute('aria-pressed', showPlain ? 'true' : 'false');
            }
        });
    });
}

/**
 * 2. Real-Time Password Requirements & Confirmation Validation
 * Mirrors Django's AUTH_PASSWORD_VALIDATORS (min length 8, not entirely numeric,
 * not similar to username/email, not a common password). Backend remains final authority.
 */
function initRegistrationValidation() {
    const registerForm = document.getElementById('registerForm');
    if (!registerForm) return;

    const pwdInput = document.getElementById('id_password');
    const confirmPwdInput = document.getElementById('id_confirm_password');
    const usernameInput = document.getElementById('id_username');
    const emailInput = document.getElementById('id_email');
    const hint = document.getElementById('passwordMatchHint');
    const reqList = document.getElementById('passwordRequirements');
    const submitBtn = registerForm.querySelector('button[type="submit"]');

    if (!pwdInput || !confirmPwdInput) return;

        const COMMON_PASSWORDS = new Set([
            'password', 'password1', 'password123', '12345678', '123456789', '1234567890',
            'qwerty123', 'qwertyuiop', 'admin123', 'welcome1', 'iloveyou', 'letmein1',
            'abc12345', 'passw0rd', 'changeme', 'alaga123', 'alaga2025', 'alaga2026',
        ]);

        function isSimilarToUser(pwd) {
            const lower = pwd.toLowerCase();
            const attrs = [];
            if (usernameInput && usernameInput.value.trim().length >= 3) {
                attrs.push(usernameInput.value.trim().toLowerCase());
            }
            if (emailInput && emailInput.value.trim()) {
                const localPart = emailInput.value.trim().toLowerCase().split('@')[0];
                if (localPart.length >= 3) attrs.push(localPart);
            }
            return attrs.some((attr) => lower.includes(attr) || attr.includes(lower));
        }

        function evaluateRules(pwd) {
            const hasValue = pwd.length > 0;
            return {
                length: pwd.length >= 8,
                notNumeric: hasValue && !/^\d+$/.test(pwd),
                notSimilar: hasValue && !isSimilarToUser(pwd),
                notCommon: hasValue && !COMMON_PASSWORDS.has(pwd.toLowerCase()),
            };
        }

        function updateValidation() {
            const pwd = pwdInput.value;
            const confirm = confirmPwdInput.value;
            const rules = evaluateRules(pwd);
            const allRulesMet = Object.values(rules).every(Boolean);

                if (reqList) {
                    reqList.querySelectorAll('.pwd-req').forEach((item) => {
                        const rule = item.getAttribute('data-rule');
                        const met = Boolean(rules[rule]);
                        item.classList.toggle('is-met', met);
                        const neutral = item.querySelector('.req-neutral');
                        const check = item.querySelector('.req-met');
                        if (neutral && check) {
                            neutral.hidden = met;
                            check.hidden = !met;
                        }
                    });
                }

                    let passwordsMatch = false;
                    if (hint) {
                        if (!confirm) {
                            hint.textContent = '';
                            hint.className = 'validation-hint';
                            confirmPwdInput.classList.remove('is-invalid');
                        } else if (pwd === confirm) {
                            passwordsMatch = true;
                            hint.textContent = 'Passwords match';
                            hint.className = 'validation-hint valid';
                            confirmPwdInput.classList.remove('is-invalid');
                        } else {
                            hint.textContent = 'Passwords do not match';
                            hint.className = 'validation-hint invalid';
                            confirmPwdInput.classList.add('is-invalid');
                        }
                    }

                    const canSubmit = allRulesMet && passwordsMatch;
                    if (submitBtn) {
                        submitBtn.disabled = !canSubmit;
                    }
                    return canSubmit;
                }

                pwdInput.addEventListener('input', updateValidation);
                confirmPwdInput.addEventListener('input', updateValidation);
                if (usernameInput) usernameInput.addEventListener('input', updateValidation);
                if (emailInput) emailInput.addEventListener('input', updateValidation);

                registerForm.addEventListener('submit', (e) => {
                    if (!updateValidation()) {
                        e.preventDefault();
                        pwdInput.focus();
                    }
                });

                updateValidation();
            }

            /**
             * 3. Double-Submit Prevention & Loading Indicator
             * Disables the submit button on submission and displays a loading spinner
             * to avoid duplicate POST actions on slower mobile networks.
             */
            function initFormSubmissionSpinners() {
                const forms = document.querySelectorAll('form:not(.inline-form)');

                forms.forEach(form => {
                    form.addEventListener('submit', function (e) {
                        if (e.defaultPrevented) return;
                        const submitBtn = this.querySelector('.submit-btn');
                        if (!submitBtn) return;

                        // If HTML5 validation fails, abort spinner display
                        if (!this.checkValidity()) {
                            return;
                        }

                        const btnText = submitBtn.querySelector('.btn-text');
                        const spinner = submitBtn.querySelector('.btn-spinner');

                        if (spinner) {
                            spinner.classList.remove('hide');
                        }
                        if (btnText) {
                            btnText.textContent = 'Processing...';
                        }

                        // Temporarily disable button to prevent rapid double-clicks
                        submitBtn.style.pointerEvents = 'none';
                        submitBtn.setAttribute('disabled', 'true');
                    });
                });
            }


            /**
             * 4. Sidebar collapse toggle (remembers state)
             */
            function initSidebar() {
                const sidebar = document.getElementById('sidebar');
                const toggle = document.getElementById('sidebarToggle');
                if (!sidebar || !toggle) return;

                if (localStorage.getItem('alagaSidebar') === 'collapsed') {
                    sidebar.classList.add('sidebar-collapsed');
                }
                toggle.addEventListener('click', () => {
                    const collapsed = sidebar.classList.toggle('sidebar-collapsed');
                    localStorage.setItem('alagaSidebar', collapsed ? 'collapsed' : 'expanded');
                });
            }

            /**
             * 5. Notification & user menu popovers (close on outside click / Escape)
             */
            function initPopovers() {
                const pairs = [
                    [document.getElementById('notifBtn'), document.getElementById('notifPanel')],
                    [document.getElementById('userMenuBtn'), document.getElementById('userMenuPanel')],
                ].filter(([btn, panel]) => btn && panel);

                const closeAll = () => pairs.forEach(([btn, panel]) => {
                    panel.style.display = 'none';
                    btn.setAttribute('aria-expanded', 'false');
                });

                pairs.forEach(([btn, panel]) => {
                    btn.addEventListener('click', (e) => {
                        e.stopPropagation();
                        const wasOpen = panel.style.display === 'block';
                        closeAll();
                        if (!wasOpen) {
                            panel.style.display = 'block';
                            btn.setAttribute('aria-expanded', 'true');
                        }
                    });
                    panel.addEventListener('click', (e) => {
                        if (e.target.closest('a, [role="menuitem"]')) {
                            closeAll();
                        } else {
                            e.stopPropagation();
                        }
                    });
                });

                const closeNotif = document.getElementById('closeNotif');
                if (closeNotif) closeNotif.addEventListener('click', closeAll);

                document.addEventListener('click', closeAll);
                document.addEventListener('keydown', (e) => {
                    if (e.key === 'Escape') {
                        const active = pairs.find(([, panel]) => panel.style.display === 'block');
                        closeAll();
                        if (active) active[0].focus();
                    }
                });
            }

            /**
             * 6. Auto-dismiss flash messages
             */
            function initAlertDismiss() {
                document.querySelectorAll('.alerts-container .alert').forEach((alert) => {
                    setTimeout(() => alert.remove(), 5000);
                });
            }
