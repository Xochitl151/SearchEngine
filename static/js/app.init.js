/**
 * 页面初始化与事件绑定
 */

$(document).on('click', '#clear-filters-btn', () => {
    clearAllFilters();
});

$(window).scroll(() => {
    if ($(window).scrollTop() > 300) {
        $('#back-to-top').addClass('show');
    } else {
        $('#back-to-top').removeClass('show');
    }
});

$('#back-to-top').on('click', () => {
    $('html, body').animate({ scrollTop: 0 }, 500);
});

$(document).ready(() => {
    initAuthSection();

    const urlParams = new URLSearchParams(window.location.search || '');
    const presetQuery = (urlParams.get('q') || '').trim();
    if (presetQuery) {
        $('#search-input').val(presetQuery);
        $('#clear-search-btn').show();
    }

    const $sortByTitle = $('#sort-by-title');
    if ($sortByTitle.length) {
        $sortByTitle.remove();
    }
    const $sortByTime = $('#sort-by-time');
    if ($sortByTime.length) {
        $sortByTime.addClass('active');
    }
    sortBy = 'time';

    // 从偏好中恢复默认排序（默认为降序）
    const savedSortOrder = localStorage.getItem(CONFIG.DEFAULT_SORT_ORDER_KEY);
    if (savedSortOrder === 'asc' || savedSortOrder === 'desc') {
        sortOrder = savedSortOrder;
    }
    updateSortButtons();

    // 从偏好中恢复默认搜索模式
    const savedMode = localStorage.getItem(CONFIG.SEARCH_MODE_KEY);
    if (savedMode === 'and' || savedMode === 'or') {
        searchMode = savedMode;
        $(`input[name="search-mode"][value="${searchMode}"]`).prop('checked', true);
    }

    $('input[name="search-mode"]').change(function () {
        searchMode = $(this).val() === 'and' ? 'and' : 'or';
        localStorage.setItem(CONFIG.SEARCH_MODE_KEY, searchMode);
        currentPage = 1;
        fetchSmsData();
    });

    $('#clear-search-history').click(() => {
        clearSearchHistory();
        renderSearchHistory();
    });

    renderSearchHistory();

    loadSources();

    $('#help-toggle').click(() => {
        $('#search-help').toggleClass('d-none');
    });

    $(document).keydown(e => {
        if (e.key === 'Escape' || e.keyCode === 27) {
            if (!$('#search-help').hasClass('d-none')) {
                $('#search-help').addClass('d-none');
            }
        }
    });

    fetchSmsData();

    $('#search-btn').click(() => {
        currentPage = 1;
        activeKeyword = '';
        $('.keyword-btn').removeClass('active');
        fetchSmsData();
        commitSearchHistoryDebounced();
    });

    const debouncedSearch = debounce(() => {
        currentPage = 1;
        activeKeyword = '';
        $('.keyword-btn').removeClass('active');
        fetchSmsData();
    }, CONFIG.SEARCH_DEBOUNCE_MS);

    $('#search-input').on('input', function () {
        if ($(this).val().trim()) {
            $('#clear-search-btn').show();
        } else {
            $('#clear-search-btn').hide();
        }
        debouncedSearch();
    });

    $('#clear-search-btn').click(function () {
        $('#search-input').val('');
        $(this).hide();
        activeKeyword = '';
        $('.keyword-btn').removeClass('active');
        currentPage = 1;
        fetchSmsData();
    });

    $('#search-input').keypress(e => {
        if (e.which === 13) {
            e.preventDefault();
            debouncedSearch.cancel && debouncedSearch.cancel();
            currentPage = 1;
            activeKeyword = '';
            $('.keyword-btn').removeClass('active');
            fetchSmsData();
            commitSearchHistoryDebounced();
        }
    });

    $(document).on('click', '.keyword-btn', function () {
        const keyword = $(this).data('keyword');

        if (activeKeyword === keyword) {
            activeKeyword = '';
            $(this).removeClass('active');
            $('#search-input').val('');
            $(this).trigger('blur');
        } else {
            activeKeyword = keyword;
            $('.keyword-btn').removeClass('active');
            $(this).addClass('active');
            $('#search-input').val(keyword);
        }

        currentPage = 1;
        fetchSmsData();
        commitSearchHistoryDebounced();
    });

    $('#search-history-list').on('click', '.history-item', function () {
        const payload = $(this).data('payload');
        if (!payload) return;

        $('#search-input').val(payload.query || '');
        startDate = payload.startDate || '';
        endDate = payload.endDate || '';
        selectedSource = payload.source || '';
        $('#start-date').val(startDate);
        $('#end-date').val(endDate);
        $('#source-filter').val(selectedSource);

        searchMode = payload.mode === 'and' ? 'and' : 'or';
        if (searchMode === 'and') {
            $('#mode-and').prop('checked', true);
        } else {
            $('#mode-or').prop('checked', true);
        }
        currentPage = 1;
        activeKeyword = '';
        $('.keyword-btn').removeClass('active');
        fetchSmsData(false);
    });

    $('#start-date, #end-date').change(function () {
        const start = $('#start-date').val();
        const end = $('#end-date').val();

        if (start && end && start > end) {
            showToast('开始日期不能大于结束日期，请重新选择', 'warning', 4000);
            if ($(this).attr('id') === 'start-date') {
                $('#start-date').val('');
                startDate = '';
            } else {
                $('#end-date').val('');
                endDate = '';
            }
            return;
        }

        startDate = start;
        endDate = end;
        currentPage = 1;
        fetchSmsData();
    });

    const today = new Date().toISOString().split('T')[0];
    $('#start-date, #end-date').attr('max', today);

    // 默认时间范围：根据“我的”页面的偏好设置自动带出
    const defaultRange = localStorage.getItem(CONFIG.DEFAULT_DATE_RANGE_KEY) || 'all';
    if (!$('#start-date').val() && !$('#end-date').val()) {
        let days = 0;
        if (defaultRange === '7') {
            days = 7;
        } else if (defaultRange === '30') {
            days = 30;
        }
        if (days > 0) {
            const start = new Date();
            start.setDate(start.getDate() - days + 1);
            const startStr = start.toISOString().split('T')[0];
            $('#start-date').val(startStr);
            $('#end-date').val(today);
            startDate = startStr;
            endDate = today;
        }
    }

    $('#source-filter').change(function () {
        selectedSource = $(this).val();
        currentPage = 1;
        fetchSmsData();
    });

    $('#sort-order').click(() => {
        sortOrder = sortOrder === 'desc' ? 'asc' : 'desc';
        updateSortButtons();
        currentPage = 1;
        fetchSmsData();
    });

    $('#export-btn').click(() => {
        exportToCSV();
    });

    // 导入数据按钮已隐藏：爬虫运行后会自动导入，无需手动操作
    // $('#import-data-btn').click(() => {
    //     importDataFromJson();
    // });

    $('#refresh-btn').click(() => {
        triggerDataRefresh();
    });

    setInterval(checkTaskStatus, 5000);
    checkTaskStatus();

    loadKeywords();

    setTimeout(() => {
        if ($('#results').is(':empty')) {
            console.log('结果区域为空，重新加载数据...');
            fetchSmsData(false);
        }
    }, 500);

    const keywordsModalEl = document.getElementById('keywordsModal');
    window.keywordsModalInstance = null;
    if (keywordsModalEl) {
        window.keywordsModalInstance = new bootstrap.Modal(keywordsModalEl);
        keywordsModalEl.addEventListener('shown.bs.modal', () => {
            loadKeywordsList();
        });
    }

    const keywordActionModalEl = document.getElementById('keywordActionModal');
    window.keywordActionModalInstance = null;
    if (keywordActionModalEl) {
        window.keywordActionModalInstance = new bootstrap.Modal(keywordActionModalEl);
    }

    $('#manage-keywords-btn').click(() => {
        if (!isUserAuthenticated()) {
            showToast('请先登录管理员账号', 'warning');
            focusLoginForm();
            return;
        }
        if (window.keywordsModalInstance) {
            window.keywordsModalInstance.show();
        } else {
            console.error('关键词管理模态框未初始化');
        }
    });

    $('#add-keyword-btn').click(() => {
        addKeyword();
    });

    $('#new-keyword-input').keypress(e => {
        if (e.which === 13) {
            addKeyword();
        }
    });

    $('#start-crawl-now-btn').click(() => {
        if (keywordActionModalInstance) {
            keywordActionModalInstance.hide();
        }
        const latestKeyword = ((window.latestAddedKeyword || '') + '').trim();
        if (latestKeyword) {
            triggerDataRefresh({ keywords: [latestKeyword] });
        } else {
            triggerDataRefresh();
        }
    });

    $('#wait-scheduled-btn').click(() => {
        if (keywordActionModalInstance) {
            keywordActionModalInstance.hide();
        }
        showToast('关键词已添加，将在下次定时任务执行时生效。', 'success');
    });

    const passwordModalEl = document.getElementById('passwordModal');
    if (passwordModalEl) {
        passwordModalInstance = new bootstrap.Modal(passwordModalEl);
        passwordModalEl.addEventListener('hidden.bs.modal', () => {
            pendingPasswordCallback = null;
            $('#modal-password-input').val('');
        });
    }

    $('#modal-password-confirm').click(() => {
        const password = ($('#modal-password-input').val() || '').trim();
        if (!password) {
            showToast('请输入刷新密码', 'warning');
            return;
        }
        fetch(buildApiUrl('api/auth/run-password'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ password })
        })
            .then(async response => {
                const data = await response.json().catch(() => ({}));
                if (!response.ok || !data.success) {
                    throw new Error(data.message || '验证失败，请重试');
                }
                return data;
            })
            .then(() => {
                runPasswordAuthorized = true;
                if (passwordModalInstance) {
                    passwordModalInstance.hide();
                }
                if (typeof pendingPasswordCallback === 'function') {
                    const callback = pendingPasswordCallback;
                    pendingPasswordCallback = null;
                    callback();
                }
            })
            .catch(error => {
                showToast(error.message || '刷新密码验证失败，请重试', 'error');
            });
    });

    $('#modal-password-clear').click(function () {
        const $btn = $(this);
        showConfirm('确定要清除此浏览器中的刷新授权状态吗？', '确认清除').then(confirmed => {
            if (!confirmed) return;

            setButtonLoading($btn, '清除中...');
            continueClearPassword($btn);
        });
    });

    checkRunPasswordSession();
});
