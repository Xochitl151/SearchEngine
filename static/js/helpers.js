/**
 * Helper module: shared configuration, state, and utility functions
 * Provides a single global namespace: window.AppHelpers
 */
(function (window, $) {
    const CONFIG = {
        PAGE_SIZE: 10,
        SEARCH_HISTORY_LIMIT: 10,
        SEARCH_HISTORY_TTL_MS: 3 * 24 * 60 * 60 * 1000,
        KEYWORD_MAX_COUNT: 5,
        SEARCH_DEBOUNCE_MS: 300,
        HISTORY_DEBOUNCE_MS: 800,
        SEARCH_HISTORY_KEY: 'be_search_history',
        SEARCH_MODE_KEY: 'be_search_mode'
    };

    const state = {
        currentPage: 1,
        totalPages: 1,
        totalRecords: 0,
        sortBy: 'time',
        sortOrder: 'desc',
        startDate: '',
        endDate: '',
        selectedSource: '',
        activeKeyword: '',
        searchMode: 'or',
        currentTokens: [],
        lastCommittedQuery: '',
        commitTimeoutId: null,
        pendingPasswordCallback: null,
        passwordModalInstance: null,
        runPasswordAuthorized: false,
        statusClearTimer: null,
        lastStatusTime: null,
        statusShown: false
    };

    const dataCache = {
        cache: new Map(),
        maxAge: 5 * 60 * 1000,
        generateKey(params) {
            return JSON.stringify(params);
        },
        get(key) {
            const item = this.cache.get(key);
            if (!item) return null;

            if (Date.now() - item.timestamp > this.maxAge) {
                this.cache.delete(key);
                return null;
            }
            return item.data;
        },
        set(key, data) {
            this.cache.set(key, { data, timestamp: Date.now() });
        },
        clear() {
            this.cache.clear();
        }
    };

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
        if (!$btn || !$btn.length) return;
        if (!$btn.data('original-html')) {
            $btn.data('original-html', $btn.html());
        }
        $btn.prop('disabled', true);
        $btn.html(`<i class="fas fa-spinner fa-spin"></i> ${loadingText}`);
    }

    function resetButtonLoading($btn) {
        if (!$btn || !$btn.length) return;
        const original = $btn.data('original-html');
        if (original) {
            $btn.html(original);
        }
        $btn.prop('disabled', false);
    }

    function showToast(message, type = 'info', duration = 3000) {
        const typeMap = {
            success: { bg: 'bg-success', icon: 'fa-check-circle' },
            error: { bg: 'bg-danger', icon: 'fa-exclamation-circle' },
            warning: { bg: 'bg-warning', icon: 'fa-exclamation-triangle' },
            info: { bg: 'bg-info', icon: 'fa-info-circle' }
        };

        const config = typeMap[type] || typeMap.info;
        const toastId = `toast-${Date.now()}`;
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

        if ($('.toast-container').length === 0) {
            $('body').append(
                '<div class="toast-container position-fixed top-0 end-0 p-3" style="z-index: 11000;"></div>'
            );
        }

        $('.toast-container').append(toastHtml);
        const toastElement = document.getElementById(toastId);
        const toast = new bootstrap.Toast(toastElement, { autohide: true, delay: duration });
        toast.show();
        toastElement.addEventListener('hidden.bs.toast', function () {
            $(this).remove();
        });
    }

    function showConfirm(message, title = '确认操作') {
        return new Promise(resolve => {
            const modalId = `confirm-modal-${Date.now()}`;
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

    function debounce(func, wait) {
        let timeout;
        return function executedFunction(...args) {
            const later = () => {
                clearTimeout(timeout);
                func(...args);
            };
            clearTimeout(timeout);
            timeout = setTimeout(later, wait);
        };
    }

    window.AppHelpers = {
        CONFIG,
        state,
        dataCache,
        showToast,
        showConfirm,
        setButtonLoading,
        resetButtonLoading,
        escapeHtml,
        debounce
    };
})(window, window.jQuery);
