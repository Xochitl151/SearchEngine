/**
 * 核心配置与通用工具（由原 script.js 拆分而来）
 * 负责：
 *   - 常量 / 全局状态
 *   - Toast、Confirm、密码弹窗等 UI 工具
 *   - 通用工具函数（防抖、HTML 转义、按钮加载态）
 *   - 本地缓存 dataCache
 *   - 清空筛选逻辑
 */

// ==================== 配置常量 ====================
const CONFIG = {
    PAGE_SIZE: 10,
    SEARCH_HISTORY_LIMIT: 10,
    SEARCH_HISTORY_TTL_MS: 3 * 24 * 60 * 60 * 1000,
    KEYWORD_MAX_COUNT: 5,
    SEARCH_DEBOUNCE_MS: 300,
    HISTORY_DEBOUNCE_MS: 800,
    SEARCH_HISTORY_KEY: 'be_search_history',
    SEARCH_MODE_KEY: 'be_search_mode',
    // 我的页面：偏好设置用到的 key
    DEFAULT_DATE_RANGE_KEY: 'be_default_date_range', // 取值：'7' | '30' | 'all'
    DEFAULT_SORT_ORDER_KEY: 'be_default_sort_order' // 取值：'asc' | 'desc'
};

// 允许通过 window.__APP_BASE_PATH__ 自定义基础路径（默认相对路径）
const APP_BASE_PATH = window.__APP_BASE_PATH__ || '';

function isAbsoluteUrl(path = '') {
    return /^(?:[a-zA-Z][\w+\-.]*:)?\/\//.test(path);
}

function buildUrl(path = '') {
    if (!path) {
        return APP_BASE_PATH || '';
    }
    if (isAbsoluteUrl(path)) {
        return path;
    }
    const trimmedPath = path.replace(/^\/+/, '');
    if (!APP_BASE_PATH) {
        return trimmedPath;
    }
    const normalizedBase = APP_BASE_PATH.endsWith('/') ? APP_BASE_PATH : `${APP_BASE_PATH}/`;
    return `${normalizedBase}${trimmedPath}`;
}

function buildApiUrl(path = '') {
    const trimmed = path.replace(/^\/+/, '');
    return buildUrl(trimmed);
}

// ==================== 全局变量 ====================
let currentPage = 1;
let totalPages = 1;
let totalRecords = 0;
// 改为 let，后续初始化会重新赋值
let sortBy = 'time';
let sortOrder = 'desc';
let startDate = '';
let endDate = '';
let selectedSource = '';
let activeKeyword = '';
let searchMode = 'or';
let currentTokens = [];
let lastCommittedQuery = '';
let commitTimeoutId = null;
let pendingPasswordCallback = null;
let passwordModalInstance = null;
let runPasswordAuthorized = false;
let statusClearTimer = null;
let lastStatusTime = null;
let statusShown = false;
let currentUser = null;  // 改为 let，因为需要在 app.auth.js 中重新赋值

// ==================== 友好的提示组件 ====================
function showToast(message, type = 'info', duration = 3000) {
    const typeMap = {
        success: { bg: 'bg-success', icon: 'fa-check-circle' },
        error: { bg: 'bg-danger', icon: 'fa-exclamation-circle' },
        warning: { bg: 'bg-warning', icon: 'fa-exclamation-triangle' },
        info: { bg: 'bg-info', icon: 'fa-info-circle' }
    };

    const config = typeMap[type] || typeMap['info'];
    const toastId = 'toast-' + Date.now();

    const toastHtml = `
        <div id="${toastId}" class="toast align-items-center text-white ${config.bg} border-0" role="alert" aria-live="assertive" aria-atomic="true">
            <div class="d-flex">
                <div class="toast-body">
                    <i class="fas ${config.icon} me-2"></i>
                    ${escapeHtml(message)}
                </div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
        </div>
    `;

    const $container = $('.toast-container');
    if ($container.length === 0) {
        $('body').append(
            '<div class="toast-container position-fixed top-0 end-0 p-3" style="z-index: 11000;"></div>'
        );
    }

    $('.toast-container').append(toastHtml);
    const toastElement = document.getElementById(toastId);
    const toast = new bootstrap.Toast(toastElement, {
        autohide: true,
        delay: duration
    });
    toast.show();

    toastElement.addEventListener('hidden.bs.toast', function () {
        $(this).remove();
    });
}

function showConfirm(message, title = '确认操作') {
    return new Promise(resolve => {
        const modalId = 'confirm-modal-' + Date.now();
        const modalHtml = `
            <div class="modal fade" id="${modalId}" tabindex="-1" aria-hidden="true">
                <div class="modal-dialog modal-dialog-centered">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title">
                                <i class="fas fa-question-circle text-primary me-2"></i>${escapeHtml(title)}
                            </h5>
                            <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
                        </div>
                        <div class="modal-body">
                            <p class="mb-0">${escapeHtml(message)}</p>
                        </div>
                        <div class="modal-footer">
                            <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">取消</button>
                            <button type="button" class="btn btn-primary confirm-btn">确定</button>
                        </div>
                    </div>
                </div>
            </div>
        `;

        $('body').append(modalHtml);
        const modalElement = document.getElementById(modalId);
        const modal = new bootstrap.Modal(modalElement);

        $(modalElement)
            .find('.confirm-btn')
            .on('click', () => {
                modal.hide();
                resolve(true);
            });

        $(modalElement).on('hidden.bs.modal', function () {
            $(this).remove();
            resolve(false);
        });

        modal.show();
    });
}

function promptForPassword(callback) {
    pendingPasswordCallback = typeof callback === 'function' ? callback : null;
    $('#modal-password-input').val('');
    if (passwordModalInstance) {
        passwordModalInstance.show();
        setTimeout(() => $('#modal-password-input').trigger('focus'), 200);
    }
}

function checkRunPasswordSession() {
    fetch(buildApiUrl('api/auth/run-password/status'))
        .then(response => response.json())
        .then(data => {
            runPasswordAuthorized = !!(data && data.authorized);
        })
        .catch(() => {
            runPasswordAuthorized = false;
        });
}

// ==================== 性能优化：缓存和防抖 ====================
const dataCache = {
    cache: new Map(),
    maxAge: 5 * 60 * 1000,

    generateKey: function (params) {
        return JSON.stringify(params);
    },

    get: function (key) {
        const item = this.cache.get(key);
        if (!item) {
            return null;
        }
        if (Date.now() - item.timestamp > this.maxAge) {
            this.cache.delete(key);
            return null;
        }
        return item.data;
    },

    set: function (key, data) {
        this.cache.set(key, {
            data: data,
            timestamp: Date.now()
        });
        if (this.cache.size > 50) {
            const firstKey = this.cache.keys().next().value;
            this.cache.delete(firstKey);
        }
    },

    clear: function () {
        this.cache.clear();
    }
};

// ==================== 安全工具函数 ====================
const HTML_ESCAPE_MAP = {
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
};

function escapeHtml(str = '') {
    return String(str).replace(/[&<>"']/g, ch => HTML_ESCAPE_MAP[ch] || ch);
}

function setButtonLoading($btn, loadingText = '处理中...') {
    if (!$btn.length) {
        return;
    }
    if (!$btn.data('original-html')) {
        $btn.data('original-html', $btn.html());
    }
    $btn.prop('disabled', true);
    $btn.html(`<i class="fas fa-spinner fa-spin"></i> ${loadingText}`);
}

function resetButtonLoading($btn) {
    if (!$btn.length) {
        return;
    }
    const original = $btn.data('original-html');
    if (original) {
        $btn.html(original);
    }
    $btn.prop('disabled', false);
}

function debounce(func, wait) {
    let timeout;
    function debounced(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    }
    debounced.cancel = () => clearTimeout(timeout);
    return debounced;
}

// ==================== 页面初始化 ====================
// ==================== 清空筛选功能 ====================
function clearAllFilters() {
    $('#search-input').val('');
    $('#clear-search-btn').hide();
    $('#start-date').val('');
    $('#end-date').val('');
    $('#source-filter').val('');
    startDate = '';
    endDate = '';
    selectedSource = '';
    activeKeyword = '';
    $('.keyword-btn').removeClass('active');
    currentPage = 1;
    searchMode = 'or';
    $('input[name="search-mode"][value="or"]').prop('checked', true);
    fetchSmsData();
}

function continueClearPassword($btn) {
    fetch(buildApiUrl('api/auth/run-password'), { method: 'DELETE' })
        .then(() => {
            runPasswordAuthorized = false;
            showToast('已清除刷新授权，下次刷新数据需要重新输入密码。', 'success');
        })
        .catch(error => {
            console.error('清除授权失败:', error);
            showToast('清除授权失败，请稍后重试', 'error');
        })
        .finally(() => {
            resetButtonLoading($btn);
        });
}

function isUserAuthenticated() {
    return !!(currentUser && (currentUser.id || currentUser.username));
}

function focusLoginForm() {
    const $usernameInput = $('#login-username');
    if ($usernameInput.length) {
        $usernameInput.trigger('focus');
    }
}
