/**
 * 收藏夹功能（前端本地存储，按账号隔离）
 * 依赖：jQuery、app.config.js（currentUser / showToast / escapeHtml 等）、app.auth.js（isUserAuthenticated）
 */

const FAVORITES_KEY_PREFIX = 'be_favorites_user_';

function getCurrentUsernameForFavorites() {
    if (currentUser && (currentUser.username || currentUser.id)) {
        return currentUser.username || String(currentUser.id);
    }
    return null;
}

function getFavoritesStorageKey() {
    const username = getCurrentUsernameForFavorites();
    if (!username) return null;
    return `${FAVORITES_KEY_PREFIX}${username}`;
}

function buildFavoriteId(item) {
    const url = (item && item.url) || '';
    const time = (item && item.time) || '';
    return `${url}___${time}`;
}

function loadFavorites() {
    const key = getFavoritesStorageKey();
    if (!key) return [];
    try {
        const raw = localStorage.getItem(key);
        if (!raw) return [];
        const parsed = JSON.parse(raw);
        if (!Array.isArray(parsed)) return [];
        return parsed;
    } catch (e) {
        console.warn('解析收藏夹数据失败，将清空本地收藏：', e);
        try {
            localStorage.removeItem(key);
        } catch (_) {}
        return [];
    }
}

function saveFavorites(list) {
    const key = getFavoritesStorageKey();
    if (!key) return;
    try {
        localStorage.setItem(key, JSON.stringify(list || []));
    } catch (e) {
        console.warn('保存收藏夹数据失败：', e);
        showToast && showToast('浏览器本地存储空间不足，无法保存收藏。', 'error');
    }
}

function isSmsFavorited(sms) {
    if (!sms || !sms.url) return false;
    const id = buildFavoriteId(sms);
    const list = loadFavorites();
    return list.some(item => item && item.id === id);
}

function toggleFavoriteItem(item) {
    const key = getFavoritesStorageKey();
    if (!key) {
        return { favorited: false, list: [], reason: 'not_logged_in' };
    }
    const list = loadFavorites();
    const id = buildFavoriteId(item);
    const index = list.findIndex(x => x && x.id === id);

    let favorited;
    if (index >= 0) {
        list.splice(index, 1);
        favorited = false;
    } else {
        const payload = {
            id,
            title: (item && item.title) || '',
            url: (item && item.url) || '',
            time: (item && item.time) || '',
            source: (item && item.source) || ''
        };
        list.unshift(payload);
        favorited = true;
    }
    saveFavorites(list);
    return { favorited, list };
}

function updateFavoriteButtonState($btn, isFavorited) {
    if (!$btn || !$btn.length) return;
    if (isFavorited) {
        $btn.addClass('favorited');
        $btn.html('<i class="fas fa-star"></i>');
    } else {
        $btn.removeClass('favorited');
        $btn.html('<i class="far fa-star"></i>');
    }
}

function syncFavoriteButtonsOnSearchPage() {
    const $buttons = $('.favorite-btn');
    if (!$buttons.length) return;

    const username = getCurrentUsernameForFavorites();
    if (!username || !isUserAuthenticated || !isUserAuthenticated()) {
        $buttons.each(function () {
            updateFavoriteButtonState($(this), false);
        });
        return;
    }

    const list = loadFavorites();
    const ids = new Set(list.map(item => item && item.id).filter(Boolean));

    $buttons.each(function () {
        const $btn = $(this);
        const url = $btn.data('url') || '';
        const time = $btn.data('time') || '';
        const id = buildFavoriteId({ url, time });
        updateFavoriteButtonState($btn, ids.has(id));
    });
}

function renderFavoritesOnMyPage() {
    const $section = $('#favorites-section');
    const $list = $('#favorites-list');

    if (!$section.length || !$list.length) {
        return;
    }

    if (!isUserAuthenticated || !isUserAuthenticated()) {
        $section.addClass('d-none');
        $list.empty();
        return;
    }

    const favorites = loadFavorites();

    if (!favorites.length) {
        $section.removeClass('d-none');
        $list.html(`
            <div class="favorites-empty">
                <i class="far fa-folder-open"></i>
                <p>暂无收藏的公告，去搜索页点击 <strong>收藏</strong> 按钮试试吧。</p>
            </div>
        `);
        return;
    }

    let html = '';
    favorites.forEach((item, index) => {
        if (!item || !item.url) return;
        const title = escapeHtml(item.title || '');
        const time = escapeHtml(item.time || '');
        const source = escapeHtml(item.source || '');
        const safeUrl = item.url;

        html += `
            <div class="favorite-item">
                <div class="favorite-index">${index + 1}</div>
                <div class="favorite-content">
                    <div class="favorite-title">
                        <a href="${safeUrl}" target="_blank" rel="noopener noreferrer">${title}</a>
                    </div>
                    <div class="favorite-meta">
                        ${time ? `<span><i class="far fa-clock"></i> 时间：${time}</span>` : ''}
                        ${source ? `<span><i class="fas fa-globe"></i> 来源：${source}</span>` : ''}
                    </div>
                </div>
            </div>
        `;
    });

    $section.removeClass('d-none');
    $list.html(html);
}

function updateFavoritesUI(isLoggedIn) {
    // isLoggedIn 目前未直接使用，但预留参数
    renderFavoritesOnMyPage();
    syncFavoriteButtonsOnSearchPage();
}

// 绑定搜索页中的收藏按钮点击事件
$(document).on('click', '.favorite-btn', function () {
    const $btn = $(this);

    if (!isUserAuthenticated || !isUserAuthenticated()) {
        if (typeof showToast === 'function') {
            showToast('请先登录账号后再使用收藏功能。', 'warning');
        }
        if (typeof focusLoginForm === 'function') {
            focusLoginForm();
        }
        return;
    }

    const item = {
        title: $btn.data('title') || '',
        url: $btn.data('url') || '',
        time: $btn.data('time') || '',
        source: $btn.data('source') || ''
    };

    const result = toggleFavoriteItem(item);
    updateFavoriteButtonState($btn, result.favorited);

    if (typeof showToast === 'function') {
        if (result.reason === 'not_logged_in') {
            showToast('请先登录账号后再使用收藏功能。', 'warning');
        } else if (result.favorited) {
            showToast('已加入收藏夹。', 'success');
        } else {
            showToast('已从收藏夹移除。', 'info');
        }
    }

    // 登录页如果打开着，也同步刷新收藏列表
    renderFavoritesOnMyPage();
});

function exportFavoritesToCSV() {
    if (!isUserAuthenticated || !isUserAuthenticated()) {
        if (typeof showToast === 'function') {
            showToast('请先登录账号后再导出收藏。', 'warning');
        }
        return;
    }

    const favorites = loadFavorites();
    if (!favorites.length) {
        if (typeof showToast === 'function') {
            showToast('当前没有可导出的收藏。', 'info');
        }
        return;
    }

    const headers = ['标题', '链接', '时间', '来源'];
    const rows = favorites.map(item => [
        item.title || '',
        item.url || '',
        item.time || '',
        item.source || ''
    ]);

    const csvLines = [headers, ...rows].map(cols => {
        return cols
            .map(col => {
                const safe = String(col || '').replace(/"/g, '""');
                return `"${safe}"`;
            })
            .join(',');
    });

    const csvContent = csvLines.join('\r\n');
    // 添加 UTF-8 BOM，确保 Excel 正确识别中文编码
    const csvWithBOM = '\ufeff' + csvContent;
    const blob = new Blob([csvWithBOM], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);

    const a = document.createElement('a');
    a.href = url;
    const ts = new Date().toISOString().replace(/[:T]/g, '-').split('.')[0];
    a.download = `我的收藏_${ts}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    if (typeof showToast === 'function') {
        showToast('已导出收藏为 CSV 文件。', 'success');
    }
}

$(document).on('click', '#favorites-export-btn', () => {
    exportFavoritesToCSV();
});
