/**
 * 搜索历史相关逻辑
 * - 本地存储最近搜索
 * - 渲染 / 清除历史
 * - 防抖提交历史记录
 */

function loadSearchHistory() {
    try {
        const raw = localStorage.getItem(CONFIG.SEARCH_HISTORY_KEY);
        if (!raw) return [];
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
            const now = Date.now();
            const fresh = parsed.filter(item => {
                const ts = Number(item && item.timestamp);
                return ts && now - ts <= CONFIG.SEARCH_HISTORY_TTL_MS;
            });
            if (fresh.length !== parsed.length) {
                try {
                    localStorage.setItem(CONFIG.SEARCH_HISTORY_KEY, JSON.stringify(fresh));
                } catch (e) {
                    // ignore storage failure
                }
            }
            return fresh;
        }
        return [];
    } catch (error) {
        console.warn('加载搜索历史失败:', error);
        return [];
    }
}

function saveSearchHistory(entry) {
    const history = loadSearchHistory();
    const key = `${entry.query}__${entry.mode}__${entry.startDate || ''}__${entry.endDate || ''}__${entry.source || ''}`;
    const filtered = history.filter(
        item =>
            `${item.query}__${item.mode}__${item.startDate || ''}__${item.endDate || ''}__${item.source || ''}` !==
            key
    );
    filtered.unshift(entry);
    const limited = filtered.slice(0, CONFIG.SEARCH_HISTORY_LIMIT);
    try {
        localStorage.setItem(CONFIG.SEARCH_HISTORY_KEY, JSON.stringify(limited));
    } catch (error) {
        console.warn('保存搜索历史失败:', error);
    }
}

function clearSearchHistory() {
    try {
        localStorage.removeItem(CONFIG.SEARCH_HISTORY_KEY);
    } catch (error) {
        console.warn('清除搜索历史失败:', error);
    }
}

function renderSearchHistory() {
    const history = loadSearchHistory();
    const $container = $('.search-history');
    const $list = $('#search-history-list');

    if (!history.length) {
        $container.addClass('d-none');
        $list.empty();
        return;
    }

    $container.removeClass('d-none');
    $list.empty();
    history.forEach(item => {
        const labelParts = [];
        labelParts.push(item.query);
        if (item.mode === 'and') {
            labelParts.push('AND');
        }
        if (item.startDate || item.endDate) {
            labelParts.push(`${item.startDate || '起'}~${item.endDate || '今'}`);
        }
        if (item.source) {
            labelParts.push(item.source);
        }
        const label = labelParts.join(' | ');
        const $item = $('<button/>', {
            class: 'history-item btn btn-light btn-sm',
            text: label
        });
        $item.data('payload', item);
        $list.append($item);
    });
}

function commitSearchHistoryDebounced() {
    if (commitTimeoutId) {
        clearTimeout(commitTimeoutId);
    }
    commitTimeoutId = setTimeout(() => {
        const q = ($('#search-input').val() || '').trim();
        if (!q || q.length < 2) return;
        const keyNow = `${q}__${searchMode}__${startDate || ''}__${endDate || ''}__${selectedSource || ''}`;
        if (lastCommittedQuery === keyNow) return;

        saveSearchHistory({
            query: q,
            mode: searchMode,
            startDate,
            endDate,
            source: selectedSource,
            timestamp: Date.now()
        });
        lastCommittedQuery = keyNow;
        renderSearchHistory();
    }, CONFIG.HISTORY_DEBOUNCE_MS);
}
