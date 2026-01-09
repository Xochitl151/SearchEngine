/**
 * 登录 / 注册表单与全局会话状态
 */

let registrationCaptchaState = {
    enabled: false,
    loading: false,
    token: null,
    expiresAt: 0,
    image: ''
};

// 控制验证码刷新频率，避免频繁点击导致缓存或资源压力
const registrationCaptchaRefreshGuard = {
    clicks: 0,
    windowMs: 30 * 1000, // 30秒窗口
    limit: 6, // 30秒内最多6次
    lockedUntil: 0
};

function initAuthSection() {
    bindLoginFormEvents();
    bindRegisterFormEvents();
    bindLogoutEvents();
    bindRegisterPanelToggle();
    initRegistrationCaptchaUI();

    // 在登录页面不显示加载提示，后台静默检测登录状态
    // 避免按钮文字闪烁，提升用户体验
    const isLoginPage = $('#login-page').length > 0;
    const $profileShell = $('#profile-shell');
    
    // 在登录页面，如果用户已经登录（从其他页面跳转过来），立即显示内容
    // 否则保持checking-auth类（HTML模板中已添加），等待检查完成
    if (isLoginPage && $profileShell.length && currentUser) {
        $profileShell.removeClass('checking-auth');
        // 移除内联样式，显示内容
        const $header = $profileShell.find('.profile-shell-header');
        const $inner = $profileShell.find('.profile-shell-inner');
        if ($header.length) {
            $header.removeAttr('style');
        }
        if ($inner.length) {
            $inner.removeAttr('style');
        }
        // 立即更新UI，不需要等待检查
        updateAuthUI(true);
    }
    
    fetchCurrentUser({ showLoading: false });

    // 如果在"我的"页面，初始化偏好设置、用户审核、管理员数据看板和侧边导航交互
    initPreferencesSection();
    initUserApprovalSection();
    initAdminDashboardSection();
    initProfileNav();
}

function bindLoginFormEvents() {
    const $loginForm = $('#login-form');
    if (!$loginForm.length) {
        return;
    }
    $loginForm.off('submit.auth').on('submit.auth', handleLoginSubmit);
    $('#login-username, #login-password')
        .off('input.auth')
        .on('input.auth', function () {
            updateAuthFeedback('');
            $(this).removeClass('error');
        });
}

function bindRegisterFormEvents() {
    const $registerForm = $('#register-form');
    if (!$registerForm.length) {
        return;
    }
    $registerForm.off('submit.auth').on('submit.auth', handleRegisterSubmit);
    $('#register-username, #register-password, #register-confirm')
        .off('input.auth')
        .on('input.auth', function () {
            updateRegisterFeedback('');
            $(this).removeClass('error');
        });
}

function bindRegisterPanelToggle() {
    const $container = $('#login-page');
    if (!$container.length) {
        return;
    }

    const $switchBtns = $('.auth-switch-btn');

    function setMode(mode) {
        if (mode === 'register') {
            $container.addClass('show-register');
        } else {
            $container.removeClass('show-register');
            mode = 'login';
        }
        updateSwitch(mode);
    }

    function updateSwitch(mode) {
        $switchBtns.removeClass('active');
        const target = mode === 'register' ? 'register' : 'login';
        $switchBtns.filter(`[data-auth-target="${target}"]`).addClass('active');
    }

    $('#register-toggle')
        .off('click.auth')
        .on('click.auth', () => {
            setMode('register');
        });

    $('#register-back')
        .off('click.auth')
        .on('click.auth', () => {
            setMode('login');
        });

    $switchBtns.off('click.authSwitch').on('click.authSwitch', function () {
        const target = $(this).data('auth-target') === 'register' ? 'register' : 'login';
        setMode(target);
    });

    updateSwitch($container.hasClass('show-register') ? 'register' : 'login');
}

function bindLogoutEvents() {
    $(document)
        .off('click.authLogout', '#logout-btn')
        .on('click.authLogout', '#logout-btn', handleLogout);
}

function initRegistrationCaptchaUI() {
    const $group = $('#register-captcha-group');
    if (!$group.length) {
        return;
    }
    $('#register-captcha-refresh')
        .off('click.captcha')
        .on('click.captcha', () => {
            // 如果被锁定，提示并阻止
            const now = Date.now();
            if (registrationCaptchaRefreshGuard.lockedUntil > now) {
                const seconds = Math.ceil(
                    (registrationCaptchaRefreshGuard.lockedUntil - now) / 1000
                );
                showToast(`刷新过于频繁，请 ${seconds}s 后再试`, 'warning');
                return;
            }
            refreshRegistrationCaptcha({ showLoading: true, force: true });
        });
    refreshRegistrationCaptcha({ showLoading: false });
}

function refreshRegistrationCaptcha(options = {}) {
    const $group = $('#register-captcha-group');
    if (!$group.length) {
        return Promise.resolve();
    }
    const showLoading = !!options.showLoading;
    const $refreshBtn = $('#register-captcha-refresh');
    if (showLoading) {
        setButtonLoading($refreshBtn, '刷新中...');
    }

    // 刷新频次统计：30秒窗口超过阈值则锁定30秒
    const now = Date.now();
    if (now - registrationCaptchaRefreshGuard.windowMs > registrationCaptchaRefreshGuard.lockedUntil) {
        // 窗口外，重置计数
        registrationCaptchaRefreshGuard.clicks = 0;
        registrationCaptchaRefreshGuard.lockedUntil = 0;
    }
    registrationCaptchaRefreshGuard.clicks += 1;
    if (registrationCaptchaRefreshGuard.clicks > registrationCaptchaRefreshGuard.limit) {
        registrationCaptchaRefreshGuard.lockedUntil = now + registrationCaptchaRefreshGuard.windowMs;
        showToast('刷新过于频繁，已暂时禁用刷新 30 秒', 'warning');
        resetButtonLoading($refreshBtn);
        return Promise.resolve();
    }

    registrationCaptchaState.loading = true;
    return fetch(buildApiUrl('api/auth/captcha'))
        .then(response => response.json())
        .then(data => {
            if (!data || data.success === false) {
                throw new Error(data && data.message ? data.message : '无法加载验证码');
            }
            if (!data.captcha_enabled) {
                registrationCaptchaState = {
                    enabled: false,
                    loading: false,
                    token: null,
                    expiresAt: 0,
                    image: ''
                };
                $group.addClass('d-none');
                return;
            }
            registrationCaptchaState = {
                enabled: true,
                loading: false,
                token: data.captcha_token || null,
                expiresAt: Date.now() + (data.expires_in || 0) * 1000,
                image: data.image || ''
            };
            $('#register-captcha-code').val('');
            updateRegistrationCaptchaUI();
        })
        .catch(error => {
            console.error('加载验证码失败:', error);
            $group.addClass('d-none');
            updateRegisterFeedback(error.message || '验证码加载失败，请稍后重试');
        })
        .finally(() => {
            registrationCaptchaState.loading = false;
            if (showLoading) {
                resetButtonLoading($refreshBtn);
            }
        });
}

function updateRegistrationCaptchaUI() {
    const $group = $('#register-captcha-group');
    const $image = $('#register-captcha-image');
    const $hint = $('#register-captcha-hint');
    if (!registrationCaptchaState.enabled || !registrationCaptchaState.image) {
        $group.addClass('d-none');
        return;
    }
    $group.removeClass('d-none');
    if ($image.length) {
        $image.attr('src', registrationCaptchaState.image);
    }
    if ($hint.length) {
        const secondsLeft = Math.max(
            0,
            Math.floor((registrationCaptchaState.expiresAt - Date.now()) / 1000)
        );
        const minutes = Math.max(1, Math.ceil(secondsLeft / 60));
        $hint.text(`验证码 ${minutes} 分钟内有效`);
    }
}

function fetchCurrentUser(options = {}) {
    // 如果已经有用户信息且不在登录页面，跳过检测（避免不必要的请求）
    const isLoginPage = $('#login-page').length > 0;
    if (currentUser && !isLoginPage) {
        return Promise.resolve();
    }

    const showLoading = !!options.showLoading;
    const $loginBtn = $('#login-submit');
    const $profileShell = $('#profile-shell');

    // 注意：showLoading 现在默认为 false，不会显示加载提示
    // 只在明确需要时才显示（比如从其他页面跳转过来需要确认状态）
    if (showLoading && $loginBtn.length && isLoginPage) {
        setButtonLoading($loginBtn, '检测登录状态...');
    }

    return fetch(buildApiUrl('api/auth/me'))
        .then(response => {
            if (!response.ok) {
                throw new Error('无法获取登录状态');
            }
            return response.json();
        })
        .then(data => {
            if (data && data.authenticated && data.user) {
                setAuthenticatedUser(data.user);
                updateAuthUI(true);
            } else {
                setAuthenticatedUser(null);
                updateAuthUI(false);
            }
        })
        .catch(error => {
            console.warn('获取登录状态失败:', error);
            setAuthenticatedUser(null);
            updateAuthUI(false);
        })
        .finally(() => {
            // 检查完成，移除检查状态类，显示内容
            // HTML模板中默认有checking-auth类，检查完成后移除
            if (isLoginPage && $profileShell.length) {
                $profileShell.removeClass('checking-auth');
            }
            // 只在显示加载提示时才重置按钮状态
            if (showLoading && $loginBtn.length && isLoginPage) {
                resetButtonLoading($loginBtn);
            }
        });
}

function handleLoginSubmit(event) {
    event.preventDefault();
    const username = ($('#login-username').val() || '').trim();
    const password = $('#login-password').val() || '';

    if (!username || !password) {
        updateAuthFeedback('请输入用户名和密码');
        focusLoginForm();
        return;
    }

    const $btn = $('#login-submit');
    setButtonLoading($btn, '登录中...');
    updateAuthFeedback('');

    fetch(buildApiUrl('api/auth/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password })
    })
        .then(async response => {
            const data = await response.json().catch(() => ({}));
            if (!response.ok || !data.success) {
                const message = data.message || '登录失败，请稍后重试';
                throw new Error(message);
            }
            return data;
        })
        .then(data => {
            setAuthenticatedUser(data.user || { username });
            updateAuthUI(true);
            const role = (currentUser && currentUser.role) || '';
            const isAdmin = role === 'admin';
            const msg = isAdmin
                ? '登录成功，已解锁管理功能。'
                : '登录成功。';
            showToast(msg, 'success');
            // 登录成功后不需要再次检测状态，直接更新UI即可
            if (typeof loadKeywords === 'function') {
                loadKeywords();
            }
            if (typeof loadKeywordsList === 'function' && $('#keywordsModal').hasClass('show')) {
                loadKeywordsList();
            }
        })
        .catch(error => {
            console.error('登录失败:', error);
            updateAuthFeedback(error.message || '登录失败，请稍后重试');
            // 添加输入框错误状态
            $('#login-username, #login-password').addClass('error');
            setTimeout(() => {
                $('#login-username, #login-password').removeClass('error');
            }, 400);
        })
        .finally(() => {
            resetButtonLoading($btn);
            $('#login-password').val('');
        });
}

function handleRegisterSubmit(event) {
    event.preventDefault();
    const username = ($('#register-username').val() || '').trim();
    const password = $('#register-password').val() || '';
    const confirmPassword = $('#register-confirm').val() || '';
    const captchaCode = ($('#register-captcha-code').val() || '').trim();
    const captchaRequired = registrationCaptchaState.enabled;

    if (!username || !password || !confirmPassword) {
        updateRegisterFeedback('请填写完整的注册信息');
        return;
    }

    if (!/^[A-Za-z0-9_]{3,20}$/.test(username)) {
        updateRegisterFeedback('用户名需为3-20位字母、数字或下划线');
        return;
    }

    if (password.length < 6) {
        updateRegisterFeedback('密码至少需要6位');
        return;
    }

    if (password !== confirmPassword) {
        updateRegisterFeedback('两次输入的密码不一致');
        return;
    }

    if (captchaRequired && !captchaCode) {
        updateRegisterFeedback('请输入验证码');
        $('#register-captcha-code').addClass('error');
        return;
    }

    const $btn = $('#register-submit');
    setButtonLoading($btn, '注册中...');
    updateRegisterFeedback('');

    fetch(buildApiUrl('api/auth/register'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            username,
            password,
            captcha_token: registrationCaptchaState.token || '',
            captcha_code: captchaCode
        })
    })
        .then(async response => {
            const data = await response.json().catch(() => ({}));
            if (!response.ok || !data.success) {
                const message = data.message || '注册失败，请稍后重试';
                throw new Error(message);
            }
            return data;
        })
        .then(data => {
            const message =
                data.message || '注册成功，已提交管理员审核，通过后才能登录使用。';
            showToast(message, 'success');
            updateRegisterFeedback(message, 'success');
            refreshRegistrationCaptcha({ showLoading: false });
            // 注册成功后切回登录面板，等待管理员审核通过后再登录
            const $container = $('#login-page');
            if ($container.length) {
                $container.removeClass('show-register');
                const $switchBtns = $('.auth-switch-btn');
                if ($switchBtns.length) {
                    $switchBtns.removeClass('active');
                    $switchBtns
                        .filter('[data-auth-target="login"]')
                        .addClass('active');
                }
            }
        })
        .catch(error => {
            console.error('注册失败:', error);
            updateRegisterFeedback(error.message || '注册失败，请稍后重试');
            // 添加输入框错误状态
            $(
                '#register-username, #register-password, #register-confirm, #register-captcha-code'
            ).addClass('error');
            setTimeout(() => {
                $(
                    '#register-username, #register-password, #register-confirm, #register-captcha-code'
                ).removeClass('error');
            }, 400);
            if (registrationCaptchaState.enabled) {
                refreshRegistrationCaptcha({ showLoading: false });
            }
        })
        .finally(() => {
            resetButtonLoading($btn);
            $('#register-password, #register-confirm').val('');
            $('#register-captcha-code').val('');
        });
}

function handleLogout(event) {
    event.preventDefault();
    // 使用被点击的按钮，支持多个退出按钮
    const $btn = $(event.currentTarget);
    setButtonLoading($btn, '退出中...');

    fetch(buildApiUrl('api/auth/logout'), { method: 'POST' })
        .then(response => response.json().catch(() => ({})))
        .catch(error => {
            console.warn('退出登录失败:', error);
            return {};
        })
        .finally(() => {
            setAuthenticatedUser(null);
            updateAuthUI(false);
            resetButtonLoading($btn);
            showToast('已退出登录', 'info');

            // 如果当前在搜索页，退出后立即刷新搜索结果，避免仍能点击之前加载的公告
            if (typeof fetchSmsData === 'function' && $('#results').length) {
                if (typeof dataCache !== 'undefined' && dataCache && typeof dataCache.clear === 'function') {
                    dataCache.clear();
                }
                // 重新从第 1 页加载，此时会因为未登录收到 401 并展示未登录提示
                if (typeof currentPage !== 'undefined') {
                    currentPage = 1;
                }
                fetchSmsData(false);
            }

            if (typeof loadKeywords === 'function') {
                loadKeywords();
            }
            if (typeof loadKeywordsList === 'function' && $('#keywordsModal').hasClass('show')) {
                loadKeywordsList();
            }
        });
}

function setAuthenticatedUser(user) {
    currentUser = user ? { ...user } : null;
}

function updateAuthUI(isLoggedIn) {
    updateHomeAuthUI(isLoggedIn);
    updateLoginPageUI(isLoggedIn);
    if (typeof updateFavoritesUI === 'function') {
        updateFavoritesUI(isLoggedIn);
    }
    if (!isLoggedIn) {
        updateAuthFeedback('');
        updateRegisterFeedback('');
    }
}

function updateHomeAuthUI(isLoggedIn) {
    const $loginBtn = $('#home-login-btn');
    const $summary = $('#home-auth-summary');
    const $username = $('#home-auth-username');
    
    // 如果元素不存在，直接返回（避免错误）
    if (!$loginBtn.length) {
        console.warn('登录按钮元素未找到: #home-login-btn');
        return;
    }
    
    // 如果摘要元素不存在，只处理登录按钮
    if (!$summary.length) {
        console.warn('登录摘要元素未找到: #home-auth-summary');
        // 仍然确保登录按钮可见
        if (!isLoggedIn || !currentUser) {
            $loginBtn.removeClass('d-none');
        } else {
            $loginBtn.addClass('d-none');
        }
        return;
    }

    if (isLoggedIn && currentUser) {
        $loginBtn.addClass('d-none');
        $summary.removeClass('d-none');
        $username.text(currentUser.username || currentUser.role || '管理员');
    } else {
        $loginBtn.removeClass('d-none');
        $summary.addClass('d-none');
        $username.text('');
    }
}

function updateLoginPageUI(isLoggedIn) {
    const $page = $('#login-page');
    if (!$page.length) {
        return;
    }

    const $profileShell = $('#profile-shell');
    if (!$profileShell.length) {
        return;
    }

    // 更新导航栏的登录/退出按钮
    const $loginBtn = $('#login-page-login-btn');
    const $summary = $('#login-page-auth-summary');
    const $username = $('#login-page-auth-username');
    
    if ($loginBtn.length) {
        if (isLoggedIn && currentUser) {
            $loginBtn.addClass('d-none');
            if ($summary.length) {
                $summary.removeClass('d-none');
                if ($username.length && currentUser.username) {
                    $username.text(currentUser.username);
                }
            }
        } else {
            $loginBtn.removeClass('d-none');
            if ($summary.length) {
                $summary.addClass('d-none');
            }
        }
    }

    const $authPanel = $('#auth-panel');
    const $requiresAuthPanels = $('.profile-panel.requires-auth');
    const $requiresAuthNavs = $('.profile-nav-item.requires-auth-nav');
    const $favoritesSection = $('#favorites-section');
    const $accountSection = $('#account-section');
    const $prefSection = $('#preferences-section');
    const $title = $('#profile-shell-title');
    const $subtitle = $('#profile-shell-subtitle');
    const $header = $profileShell.find('.profile-shell-header');
    const $inner = $profileShell.find('.profile-shell-inner');

    const loggedIn = !!(isLoggedIn && currentUser);
    const isAdmin = !!(currentUser && currentUser.role === 'admin');
    const activePanelIdBefore = getActiveProfilePanelId();

    // 检查完成，移除内联样式和checking-auth类，显示内容
    // 使用removeAttr确保完全移除内联样式
    if ($header.length) {
        $header.css('display', '').removeAttr('style');
    }
    if ($inner.length) {
        $inner.css('display', '').removeAttr('style');
    }
    // 确保移除checking-auth类
    $profileShell.removeClass('checking-auth');

        if (loggedIn) {
        $profileShell.removeClass('auth-only').addClass('logged-in');
        $authPanel.addClass('d-none');
        $requiresAuthPanels.removeClass('d-none');
        $requiresAuthNavs.removeClass('d-none');
        $favoritesSection.removeClass('d-none');
        $accountSection.removeClass('d-none');
        $prefSection.removeClass('d-none');
        toggleProfileNavAccess(true);
        updateAdminSectionsVisibility();

        // 仅在当前面板不可见或仍是登录面板时才切换，避免用户审核面板被强制跳回导致闪烁
        const shouldFallbackToAccount =
            !activePanelIdBefore ||
            activePanelIdBefore === 'auth-panel' ||
            $('#' + activePanelIdBefore).hasClass('d-none');
        if (shouldFallbackToAccount) {
            // 无论是否为管理员，登录后默认进入「账号」面板，避免自动跳到审核或看板导致体验突兀
            const defaultPanel = 'account-panel';
            setActiveProfilePanel(defaultPanel);
        } else if (isAdmin && activePanelIdBefore === 'user-approval-panel') {
            // 刚登录且当前就在审核面板，刷新列表但不强制切换
            loadPendingUsers({ showLoading: false });
        }

        // 避免重复设置相同的文字，防止文字闪烁和布局偏移
        if ($title.length && $title.text() !== '我的') {
            $title.text('我的');
        }
        if ($subtitle.length && $subtitle.text() !== '管理账号信息、搜索偏好与收藏') {
            $subtitle.text('管理账号信息、搜索偏好与收藏');
        }

        updateAccountSummary();
        refreshPreferencesUIFromStorage();
    } else {
        $profileShell.removeClass('logged-in').addClass('auth-only');
        $authPanel.removeClass('d-none');
        $requiresAuthPanels.addClass('d-none');
        $requiresAuthNavs.addClass('d-none');
        $favoritesSection.addClass('d-none');
        $accountSection.addClass('d-none');
        $prefSection.addClass('d-none');
        toggleProfileNavAccess(false);
        setActiveProfilePanel('auth-panel');

        // 避免重复设置相同的文字，防止文字闪烁和布局偏移
        if ($title.length && $title.text() !== '登录 / 注册') {
            $title.text('登录 / 注册');
        }
        if ($subtitle.length && $subtitle.text() !== '登录后即可管理账号、偏好与收藏') {
            $subtitle.text('登录后即可管理账号、偏好与收藏');
        }
    }
}

function updateAuthFeedback(message, type = 'error') {
    const $feedback = $('#auth-feedback');
    if (!$feedback.length) {
        return;
    }

    $feedback.removeClass('text-danger text-success text-muted').text('');

    if (!message) {
        return;
    }

    let className = 'text-danger';
    if (type === 'success') {
        className = 'text-success';
    } else if (type === 'info') {
        className = 'text-muted';
    }

    $feedback.addClass(className).text(message);
}

function updateRegisterFeedback(message, type = 'error') {
    const $feedback = $('#register-feedback');
    if (!$feedback.length) {
        return;
    }

    $feedback.removeClass('text-danger text-success text-muted').text('');

    if (!message) {
        return;
    }

    let className = 'text-danger';
    if (type === 'success') {
        className = 'text-success';
    } else if (type === 'info') {
        className = 'text-muted';
    }

    $feedback.addClass(className).text(message);
}

function handleAuthExpired() {
    setAuthenticatedUser(null);
    updateAuthUI(false);
    updateAuthFeedback('登录状态已过期，请重新登录', 'error');
    focusLoginForm();
}

// ==================== 我的页面：账号信息 & 偏好 ====================
function updateAccountSummary() {
    const $username = $('#account-username');
    const $roleBadge = $('#account-role-badge');
    const $roleText = $('#account-role-text');
    const $favCount = $('#account-fav-count');

    if (!$username.length) {
        return;
    }

    const name = (currentUser && (currentUser.username || currentUser.role)) || '团队成员';
    const role = (currentUser && currentUser.role) || 'member';

    $username.text(name);

    let roleLabel = '成员';
    if (role === 'admin') {
        roleLabel = '管理员';
        $roleBadge.removeClass('badge-secondary').addClass('badge-admin');
    } else {
        $roleBadge.removeClass('badge-admin').addClass('badge-secondary');
    }
    $roleBadge.text(roleLabel);

    $roleText.text(role === 'admin' ? '管理员（可管理关键词与数据）' : '普通成员');

    if (typeof loadFavorites === 'function') {
        const list = loadFavorites();
        $favCount.text(Array.isArray(list) ? list.length : 0);
    }

    // 同步显示当前偏好标签
    const searchMode = localStorage.getItem(CONFIG.SEARCH_MODE_KEY) === 'and' ? 'and' : 'or';
    const dateRange = localStorage.getItem(CONFIG.DEFAULT_DATE_RANGE_KEY) || 'all';

    const $modeLabel = $('#account-search-mode-label');
    const $dateLabel = $('#account-date-range-label');

    if ($modeLabel.length) {
        $modeLabel.text(searchMode === 'and' ? '全部匹配 (AND)' : '任意匹配 (OR)');
    }
    if ($dateLabel.length) {
        if (dateRange === '7') {
            $dateLabel.text('最近 7 天');
        } else if (dateRange === '30') {
            $dateLabel.text('最近 30 天');
        } else {
            $dateLabel.text('全部时间');
        }
    }
}

function initPreferencesSection() {
    const $section = $('#preferences-section');
    if (!$section.length) {
        return;
    }

    // 初始化 UI 状态
    refreshPreferencesUIFromStorage();

    // 搜索模式
    $('#pref-search-mode')
        .off('click.pref')
        .on('click.pref', '.pref-pill', function () {
            const mode = $(this).data('pref-search-mode') === 'and' ? 'and' : 'or';
            localStorage.setItem(CONFIG.SEARCH_MODE_KEY, mode);
            refreshPreferencesUIFromStorage();
            updateAccountSummary();
            if (typeof showToast === 'function') {
                showToast('已更新默认搜索模式，下次进入搜索页生效。', 'success', 2200);
            }
        });

    // 时间范围
    $('#pref-date-range')
        .off('click.pref')
        .on('click.pref', '.pref-pill', function () {
            const value = $(this).data('pref-date-range');
            const allowed = ['7', '30', 'all'];
            const finalValue = allowed.includes(String(value)) ? String(value) : 'all';
            localStorage.setItem(CONFIG.DEFAULT_DATE_RANGE_KEY, finalValue);
            refreshPreferencesUIFromStorage();
            updateAccountSummary();
            if (typeof showToast === 'function') {
                showToast('已更新默认时间范围，下次进入搜索页生效。', 'success', 2200);
            }
        });

    // 排序方式
    $('#pref-sort-order')
        .off('click.pref')
        .on('click.pref', '.pref-pill', function () {
            const value = $(this).data('pref-sort-order');
            const finalValue = value === 'asc' ? 'asc' : 'desc';
            localStorage.setItem(CONFIG.DEFAULT_SORT_ORDER_KEY, finalValue);
            refreshPreferencesUIFromStorage();
            if (typeof showToast === 'function') {
                showToast('已更新默认排序方式，下次进入搜索页生效。', 'success', 2200);
            }
        });
}

// ==================== 我的页面：用户审核（仅管理员） ====================
function initUserApprovalSection() {
    const $section = $('#user-approval-section');
    if (!$section.length) {
        return;
    }

    $('#user-approval-refresh-btn')
        .off('click.userApproval')
        .on('click.userApproval', function () {
            loadPendingUsers({ showLoading: true });
        });

    $('#user-approval-table')
        .off('click.userApproval')
        .on(
            'click.userApproval',
            '.user-approve-btn, .user-reject-btn, .user-disable-btn',
            function () {
                const $btn = $(this);
                const $row = $btn.closest('tr');
                const userId = Number($row.data('user-id'));
                const username =
                    $row.data('username') ||
                    ($row.find('.user-name-cell').text() || '').trim();
                const rawStatus = String(
                    $row.data('status') || ''
                ).toLowerCase();
                if (!userId) {
                    return;
                }

                const isApprove = $btn.hasClass('user-approve-btn');
                const isReject = $btn.hasClass('user-reject-btn');
                const isDisable = $btn.hasClass('user-disable-btn');

                let apiPath = '';
                let actionText = '';
                let confirmMessage = '';

                if (isDisable) {
                    actionText = '停用';
                    apiPath = `api/users/${userId}/disable`;
                    confirmMessage = `确定将用户「${username}」账号停用吗？停用后将无法登录，但可在此处重新启用。`;
                } else if (isApprove) {
                    const isEnable =
                        rawStatus === 'disabled' || rawStatus === 'rejected';
                    actionText = isEnable ? '启用' : '通过';
                    apiPath = `api/auth/users/${userId}/approve`;
                    confirmMessage = isEnable
                        ? `确定重新启用用户「${username}」账号吗？`
                        : `确定通过用户「${username}」的注册申请吗？`;
                } else if (isReject) {
                    actionText = '拒绝';
                    apiPath = `api/auth/users/${userId}/reject`;
                    confirmMessage = `确定将用户「${username}」标记为拒绝吗？拒绝后将无法登录，但可在此处再次通过审核恢复。`;
                } else {
                    return;
                }

                showConfirm(confirmMessage, `确认${actionText}`)
                    .then(confirmed => {
                        if (!confirmed) return;

                        setButtonLoading($btn, `${actionText}中...`);
                        return fetch(buildApiUrl(apiPath), {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' }
                        })
                            .then(async response => {
                                const data = await response
                                    .json()
                                    .catch(() => ({}));
                                if (response.status === 401) {
                                    handleAuthExpired();
                                    throw new Error(
                                        data.message ||
                                            '登录状态已过期，请重新登录'
                                    );
                                }
                                if (response.status === 403) {
                                    throw new Error(
                                        data.message || '权限不足，仅管理员可操作'
                                    );
                                }
                                if (!response.ok || data.success === false) {
                                    throw new Error(
                                        data.message ||
                                            `${actionText}失败，请稍后重试`
                                    );
                                }
                                const msg =
                                    data.message ||
                                    (isDisable
                                        ? '已停用该用户账号'
                                        : isApprove
                                          ? '操作成功，账号已启用'
                                          : '已拒绝该用户');
                                showToast(msg, 'success');
                                // 刷新列表，但不再显示刷新按钮的加载态
                                return loadPendingUsers({ showLoading: false });
                            })
                            .catch(error => {
                                console.error(`${actionText}用户失败:`, error);
                                showToast(
                                    error.message ||
                                        `${actionText}失败，请稍后重试`,
                                    'error'
                                );
                            })
                            .finally(() => {
                                resetButtonLoading($btn);
                            });
                    })
                    .catch(() => {
                        // 用户取消，无需额外处理
                    });
            }
        );
}

// ==================== 我的页面：管理员数据看板（仅管理员） ====================
function initAdminDashboardSection() {
    const $section = $('#admin-dashboard-section');
    if (!$section.length) {
        return;
    }

    $('#admin-dashboard-refresh-btn')
        .off('click.adminDashboard')
        .on('click.adminDashboard', function () {
            loadAdminDashboardSummary({ showLoading: true });
        });
}

function loadAdminDashboardSummary(options = {}) {
    const showLoading = !!options.showLoading;
    const $section = $('#admin-dashboard-section');
    if (!$section.length) {
        return;
    }

    const $btn = $('#admin-dashboard-refresh-btn');
    if (showLoading && $btn.length) {
        setButtonLoading($btn, '加载中...');
    }

    // 管理员才会真正请求接口，防止误调用
    const isAdmin = !!(currentUser && currentUser.role === 'admin');
    if (!isAdmin) {
        if (showLoading && $btn.length) {
            resetButtonLoading($btn);
        }
        return;
    }

    fetch(buildApiUrl('api/admin/dashboard/summary'))
        .then(async response => {
            const data = await response.json().catch(() => ({}));
            if (response.status === 401) {
                handleAuthExpired();
                throw new Error(data.message || '登录状态已过期，请重新登录');
            }
            if (response.status === 403) {
                throw new Error(data.message || '权限不足，仅管理员可查看数据看板');
            }
            if (!response.ok || data.success === false) {
                throw new Error(
                    data.message || '加载数据看板统计失败，请稍后重试'
                );
            }
            renderAdminDashboard(data);
            $section.removeClass('d-none');
        })
        .catch(error => {
            console.error('加载管理员数据看板失败:', error);
            if (typeof showToast === 'function') {
                showToast(error.message || '加载数据看板失败，请稍后再试', 'error');
            }
        })
        .finally(() => {
            if (showLoading && $btn.length) {
                resetButtonLoading($btn);
            }
        });
}

function renderAdminDashboard(payload = {}) {
    const overview = payload.overview || {};
    const keywords = (payload.keywords && payload.keywords.top_keywords_30d) || [];
    const quality = payload.quality || {};

    // KPI 卡片
    const total = Number(overview.total || 0);
    const total7d = Number(overview.total_7d || 0);
    const total30d = Number(overview.total_30d || 0);
    $('#admin-kpi-total').text(total.toLocaleString());
    $('#admin-kpi-7d').text(total7d.toLocaleString());
    $('#admin-kpi-30d').text(total30d.toLocaleString());

    // 来源 TOP5
    const bySource = overview.by_source_top5 || [];
    const $sourceTbody = $('#admin-source-tbody');
    $sourceTbody.empty();
    if (!bySource.length) {
        $sourceTbody.append(
            '<tr><td colspan="3" class="text-muted small">无数据（可能近 30 天暂无记录）。</td></tr>'
        );
    } else {
        bySource.forEach((item, idx) => {
            const source =
                (item && item.source) || '未填写来源';
            const count = Number(item && item.count ? item.count : 0);
            $sourceTbody.append(
                `<tr>
                    <td>${idx + 1}</td>
                    <td>${escapeHtml(source)}</td>
                    <td>${count.toLocaleString()}</td>
                </tr>`
            );
        });
    }

    // 关键词 TOP10
    const $kwTbody = $('#admin-keyword-tbody');
    $kwTbody.empty();
    if (!keywords.length) {
        $kwTbody.append(
            '<tr><td colspan="3" class="text-muted small">无数据（sms.keyword 字段为空或近 30 天无记录）。</td></tr>'
        );
    } else {
        keywords.forEach((item, idx) => {
            const kw = (item && item.keyword) || '';
            const count = Number(item && item.count ? item.count : 0);
            $kwTbody.append(
                `<tr>
                    <td>${idx + 1}</td>
                    <td>${escapeHtml(kw)}</td>
                    <td>${count.toLocaleString()}</td>
                </tr>`
            );
        });
    }

    // 数据质量
    const missingRates = quality.missing_rates || {};
    function formatRate(v) {
        const num = Number(v || 0);
        return (num * 100).toFixed(1) + '%';
    }
    $('#admin-miss-title').text(formatRate(missingRates.title));
    $('#admin-miss-url').text(formatRate(missingRates.url));
    $('#admin-miss-time').text(formatRate(missingRates.time));
    $('#admin-miss-source').text(formatRate(missingRates.source));
    $('#admin-dup-url').text(formatRate(quality.duplicate_rate));
}

function loadPendingUsers(options = {}) {
    const $section = $('#user-approval-section');
    if (!$section.length) {
        return Promise.resolve();
    }

    const showLoading = !!options.showLoading;
    const $summary = $('#user-approval-summary');
    const $empty = $('#user-approval-empty');
    const $table = $('#user-approval-table');
    const $tbody = $table.find('tbody');
    const $refreshBtn = $('#user-approval-refresh-btn');

    $empty.hide();
    if (showLoading) {
        setButtonLoading($refreshBtn, '刷新中...');
        if ($summary.length) {
            $summary.text('正在加载用户列表...');
        }
    } else if ($summary.length && !$summary.text()) {
        $summary.text('点击右上角“刷新列表”以获取用户列表。');
    }

    return fetch(buildApiUrl('api/auth/pending-users'))
        .then(async response => {
            const data = await response.json().catch(() => ({}));
            if (response.status === 401) {
                handleAuthExpired();
                throw new Error(data.message || '登录状态已过期，请重新登录');
            }
            if (response.status === 403) {
                throw new Error(
                    data.message || '权限不足，仅管理员可查看用户审核'
                );
            }
            if (!response.ok || data.success === false) {
                throw new Error(
                    data.message || '加载待审核用户失败，请稍后重试'
                );
            }

            const users = Array.isArray(data.users) ? data.users : [];
            $tbody.empty();

            if (!users.length) {
                $table.hide();
                $empty.show();
                if ($summary.length) {
                    $summary.text('当前没有任何非管理员账号。');
                }
                return;
            }

            $table.show();
            $empty.hide();

            users.forEach((user, index) => {
                const id = user.id;
                const username = user.username || '';
                const role = user.role || 'user';
                const createdAt = user.created_at || '';
                const rawStatus = String(user.status || '').toLowerCase();

                const displayRole = role === 'admin' ? '管理员' : '成员';
                const roleBadgeClass =
                    role === 'admin' ? 'badge bg-success' : 'badge bg-secondary';

                let displayStatus = '待审核';
                let statusBadgeClass = 'badge bg-warning text-dark';
                if (rawStatus === 'approved') {
                    displayStatus = '已通过';
                    statusBadgeClass = 'badge bg-success';
                } else if (rawStatus === 'rejected') {
                    displayStatus = '已拒绝';
                    statusBadgeClass = 'badge bg-danger';
                } else if (rawStatus === 'disabled') {
                    displayStatus = '已停用';
                    statusBadgeClass = 'badge bg-secondary';
                }

                let actionButtonsHtml = '';
                if (rawStatus === 'pending') {
                    actionButtonsHtml = `
                        <button type="button" class="btn btn-sm btn-success user-approve-btn me-2">
                            <i class="fas fa-check me-1"></i> 通过
                        </button>
                        <button type="button" class="btn btn-sm btn-outline-danger user-reject-btn">
                            <i class="fas fa-times me-1"></i> 拒绝
                        </button>
                    `;
                } else if (rawStatus === 'approved') {
                    actionButtonsHtml = `
                        <button type="button" class="btn btn-sm btn-outline-warning user-disable-btn">
                            <i class="fas fa-ban me-1"></i> 停用
                        </button>
                    `;
                } else if (rawStatus === 'disabled') {
                    actionButtonsHtml = `
                        <button type="button" class="btn btn-sm btn-success user-approve-btn me-2">
                            <i class="fas fa-play me-1"></i> 启用
                        </button>
                        <button type="button" class="btn btn-sm btn-outline-danger user-reject-btn">
                            <i class="fas fa-times me-1"></i> 拒绝
                        </button>
                    `;
                } else if (rawStatus === 'rejected') {
                    actionButtonsHtml = `
                        <button type="button" class="btn btn-sm btn-success user-approve-btn">
                            <i class="fas fa-check me-1"></i> 再次通过
                        </button>
                    `;
                }

                const rowHtml = `
                    <tr data-user-id="${id}" data-username="${escapeHtml(
                    username
                )}" data-status="${rawStatus}">
                        <td class="text-muted small" style="width: 56px;">${index +
                            1}</td>
                        <td class="user-name-cell">
                            <span class="fw-semibold">${escapeHtml(
                                username
                            )}</span>
                        </td>
                        <td>
                            <span class="${roleBadgeClass}">${displayRole}</span>
                        </td>
                        <td>
                            <span class="${statusBadgeClass}">${displayStatus}</span>
                        </td>
                        <td class="text-muted small">${escapeHtml(
                            createdAt
                        )}</td>
                        <td class="text-end">
                            ${actionButtonsHtml}
                        </td>
                    </tr>
                `;
                $tbody.append(rowHtml);
            });

            if ($summary.length) {
                $summary.text(
                    `当前共有 ${users.length} 个非管理员账号（状态包括待审核 / 已通过 / 已拒绝 / 已停用）。`
                );
            }
        })
        .catch(error => {
            console.error('加载用户列表失败:', error);
            if ($summary.length) {
                $summary.text(
                    error.message || '加载用户列表失败，请稍后重试。'
                );
            }
            showToast(
                error.message || '加载用户列表失败，请稍后重试',
                'error'
            );
        })
        .finally(() => {
            if (showLoading) {
                resetButtonLoading($refreshBtn);
            }
        });
}

function updateAdminSectionsVisibility() {
    const $page = $('#login-page');
    if (!$page.length) {
        return false;
    }
    const isAdmin = !!(currentUser && currentUser.role === 'admin');
    const $adminNavItems = $(
        '.profile-nav-item[data-requires-admin="true"]'
    );
    const $adminPanels = $('.profile-panel[data-requires-admin="true"]');
    const $section = $('#user-approval-section');

    if (isAdmin) {
        $adminNavItems.removeClass('d-none');
        $adminPanels.removeClass('d-none');
        if ($section.length) {
            $section.removeClass('d-none');
        }
    } else {
        $adminNavItems.addClass('d-none');
        $adminPanels.addClass('d-none');
        if ($section.length) {
            $section.addClass('d-none');
        }

        const $nav = $('#profile-nav');
        if ($nav.length) {
            const $activeAdminNav = $nav
                .find('.profile-nav-item.active')
                .filter('[data-requires-admin="true"]');
            if ($activeAdminNav.length) {
                setActiveProfilePanel('account-panel');
            }
        }
    }
    return isAdmin;
}

function refreshPreferencesUIFromStorage() {
    const $section = $('#preferences-section');
    if (!$section.length) {
        return;
    }

    const mode = localStorage.getItem(CONFIG.SEARCH_MODE_KEY) === 'and' ? 'and' : 'or';
    const dateRange = localStorage.getItem(CONFIG.DEFAULT_DATE_RANGE_KEY) || 'all';
    const sortOrder =
        localStorage.getItem(CONFIG.DEFAULT_SORT_ORDER_KEY) === 'asc' ? 'asc' : 'desc';

    $('#pref-search-mode .pref-pill').each(function () {
        const v = $(this).data('pref-search-mode');
        $(this).toggleClass('active', v === mode);
    });

    $('#pref-date-range .pref-pill').each(function () {
        const v = String($(this).data('pref-date-range'));
        $(this).toggleClass('active', v === String(dateRange));
    });

    $('#pref-sort-order .pref-pill').each(function () {
        const v = $(this).data('pref-sort-order');
        $(this).toggleClass('active', v === sortOrder);
    });
}

function setActiveProfilePanel(panelId) {
    if (!panelId) return;
    const $panel = $('#' + panelId);
    if (!$panel.length) return;

    $('.profile-panel').addClass('d-none');
    $panel.removeClass('d-none');

    const $nav = $('#profile-nav');
    if ($nav.length) {
        $nav.find('.profile-nav-item').removeClass('active');
        const $btn = $nav.find(`.profile-nav-item[data-target-panel="${panelId}"]`);
        if ($btn.length) {
            $btn.addClass('active');
        }
    }
}

function getActiveProfilePanelId() {
    const $panel = $('.profile-panel').not('.d-none').first();
    return $panel.length ? $panel.attr('id') : null;
}

function toggleProfileNavAccess(canAccess) {
    const $nav = $('#profile-nav');
    if (!$nav.length) return;

    $nav.find('.profile-nav-item').each(function () {
        const $btn = $(this);
        const requiresAuth = String($btn.data('requires-auth')) === 'true';
        if (!requiresAuth) return;
        if (canAccess) {
            $btn.removeClass('disabled');
        } else {
            $btn.addClass('disabled');
        }
    });
}

function initProfileNav() {
    const $nav = $('#profile-nav');
    if (!$nav.length) {
        return;
    }

    $nav.off('click.profile').on('click.profile', '.profile-nav-item', function () {
        const $btn = $(this);
        const target = $btn.data('target-panel');
        if (!target) return;

        const requiresAuth = String($btn.data('requires-auth')) === 'true';
        const requiresAdmin = String($btn.data('requires-admin')) === 'true';

        if (requiresAuth && !isUserAuthenticated()) {
            if (typeof showToast === 'function') {
                showToast('请先登录账号后再查看此内容', 'warning');
            }
            setActiveProfilePanel('auth-panel');
            return;
        }

        if (requiresAdmin) {
            const isAdmin = !!(currentUser && currentUser.role === 'admin');
            if (!isAdmin) {
                if (typeof showToast === 'function') {
                    showToast('仅管理员可以访问此功能', 'warning');
                }
                setActiveProfilePanel('account-panel');
                return;
            }
            // 管理员点击“用户审核”或“数据看板”时自动加载数据
            if (target === 'user-approval-panel') {
                loadPendingUsers({ showLoading: true });
            } else if (target === 'admin-dashboard-panel') {
                loadAdminDashboardSummary({ showLoading: true });
            }
        }

        setActiveProfilePanel(target);
    });

    setActiveProfilePanel('auth-panel');
}
