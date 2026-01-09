/**
 * 关键词管理相关逻辑
 */

const editMode = false;
window.latestAddedKeyword = window.latestAddedKeyword || '';

function loadKeywords() {
    const container = $('#keyword-buttons');
    container.html('<div class="loading"><div class="spinner"></div></div>');

    fetch(buildApiUrl('api/keywords'))
        .then(response => {
            if (response.status === 401) {
                const error = new Error('AUTH_REQUIRED');
                error.code = 'AUTH_REQUIRED';
                throw error;
            }
            if (!response.ok) {
                throw new Error(`HTTP错误: ${response.status}`);
            }
            return response.json();
        })
        .then(data => {
            if (!data || !data.keywords) {
                throw new Error('API返回数据格式错误');
            }

            container.empty();

            const defaultKeywords = data.keywords.filter(k => k.is_default);
            const userKeywords = data.keywords.filter(k => !k.is_default && k.enabled);

            if (defaultKeywords.length === 0 && userKeywords.length === 0) {
                container.html('<span class="text-muted">暂无关键词</span>');
                return;
            }

            defaultKeywords.forEach(kw => {
                const btn = $(`
                    <button class="keyword-btn keyword-btn-default" 
                            data-keyword="${escapeHtml(kw.keyword)}" 
                            data-is-default="true">
                        ${escapeHtml(kw.keyword)}
                    </button>
                `);
                container.append(btn);
            });

            userKeywords.forEach(kw => {
                const btn = $(`
                    <button class="keyword-btn keyword-btn-user" 
                            data-keyword="${escapeHtml(kw.keyword)}" 
                            data-id="${kw.id}"
                            data-is-default="false">
                        ${escapeHtml(kw.keyword)}
                    </button>
                `);
                container.append(btn);
            });
        })
        .catch(error => {
            console.error('加载关键词失败:', error);
            if (error.code === 'AUTH_REQUIRED') {
                container.html('<span class="text-muted">登录后可查看并管理关键词</span>');
                return;
            }
            if (container.children().length === 0) {
                container.html('<span class="text-danger">关键词加载失败，请刷新页面重试</span>');
            }
        });
}

function loadKeywordsList() {
    const container = $('#keywords-list');
    container.html('<div class="loading"><div class="spinner"></div></div>');

    fetch(buildApiUrl('api/keywords'))
        .then(response => {
            if (response.status === 401) {
                const error = new Error('AUTH_REQUIRED');
                error.code = 'AUTH_REQUIRED';
                throw error;
            }
            return response.json();
        })
        .then(data => {
            container.empty();

            const defaultKeywords = data.keywords.filter(k => k.is_default);
            const userKeywords = data.keywords.filter(k => !k.is_default);

            if (defaultKeywords.length > 0) {
                const defaultSection = $(`
                    <div class="w-100 mb-3">
                        <div class="text-muted small mb-2">
                            <i class="fas fa-lock"></i> 默认关键词（固定，不可删除）
                        </div>
                        <div class="default-keywords-list d-flex flex-wrap gap-2"></div>
                    </div>
                `);
                const defaultList = defaultSection.find('.default-keywords-list');

                defaultKeywords.forEach(kw => {
                    const badge = $(`
                        <span class="keyword-badge keyword-badge-default">
                            ${kw.keyword}
                            <i class="fas fa-lock ms-2" style="font-size: 0.75em; opacity: 0.7;"></i>
                        </span>
                    `);
                    defaultList.append(badge);
                });

                container.append(defaultSection);
            }

            if (userKeywords.length > 0 || defaultKeywords.length > 0) {
                const userSection = $(`
                    <div class="w-100">
                        <div class="text-muted small mb-2">
                            <i class="fas fa-user"></i> 用户自定义关键词
                        </div>
                        <div class="user-keywords-list d-flex flex-wrap gap-2"></div>
                    </div>
                `);
                const userList = userSection.find('.user-keywords-list');

                userKeywords.forEach(kw => {
                    const badge = $(`
                        <span class="keyword-badge keyword-badge-user position-relative" 
                              data-id="${kw.id}">
                            ${kw.keyword}
                            <button class="keyword-delete-btn" 
                                    onclick="deleteKeyword(${kw.id}, '${kw.keyword}')"
                                    title="删除关键词">
                                <i class="fas fa-times"></i>
                            </button>
                        </span>
                    `);
                    userList.append(badge);
                });

                container.append(userSection);
            }

            if (defaultKeywords.length === 0 && userKeywords.length === 0) {
                container.html('<p class="text-muted">暂无关键词</p>');
            }
        })
        .catch(error => {
            console.error('加载关键词列表失败:', error);
            if (error.code === 'AUTH_REQUIRED') {
                $('#keywords-list').html(
                    '<p class="text-muted mb-0">登录后可管理自定义关键词。</p>'
                );
                return;
            }
            $('#keywords-list').html('<p class="text-danger">加载失败，请刷新页面重试</p>');
        });
}

function addKeyword() {
    if (!isUserAuthenticated()) {
        showToast('请先登录管理员账号', 'warning');
        focusLoginForm();
        return;
    }

    const keywordInput = $('#new-keyword-input');
    const addBtn = $('#add-keyword-btn');
    const keyword = keywordInput.val().trim();

    if (!keyword) {
        showToast('请输入关键词', 'warning');
        return;
    }

    if (keyword.length < 2) {
        showToast('关键词至少需要2个字符', 'warning');
        return;
    }

    if (keyword.length > 50) {
        showToast('关键词不能超过50个字符', 'warning');
        return;
    }

    setButtonLoading(addBtn, '添加中...');

    fetch(buildApiUrl('api/keywords'), {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ keyword: keyword })
    })
        .then(async response => {
            const data = await response.json().catch(() => ({}));
            
            if (response.status === 401) {
                const error = new Error('AUTH_REQUIRED');
                error.code = 'AUTH_REQUIRED';
                throw error;
            }
            
            if (response.status === 403) {
                const error = new Error(data.message || data.error || '权限不足');
                error.code = 'PERMISSION_DENIED';
                error.message = data.message || data.error || '需要管理员权限';
                throw error;
            }
            
            return data;
        })
        .then(data => {
            if (data.success) {
                keywordInput.val('');
                window.latestAddedKeyword = keyword;
                loadKeywords();
                loadKeywordsList();

                if (window.keywordActionModalInstance) {
                    $('#added-keyword-name').text(keyword);
                    window.keywordActionModalInstance.show();
                } else {
                    showToast('关键词添加成功！', 'success');
                }
            } else {
                showToast('添加失败: ' + (data.error || data.message || '未知错误'), 'error');
            }
        })
        .catch(error => {
            console.error('添加关键词失败:', error);
            if (error.code === 'AUTH_REQUIRED') {
                showToast('登录状态已失效，请重新登录后再试。', 'warning');
                focusLoginForm();
                return;
            }
            if (error.code === 'PERMISSION_DENIED') {
                showToast(error.message || '需要管理员权限', 'warning');
                return;
            }
            showToast('添加失败: ' + (error.message || '请稍后重试'), 'error');
        })
        .finally(() => {
            resetButtonLoading(addBtn);
        });
}

window.deleteKeyword = function (keywordId, keywordName) {
    if (!isUserAuthenticated()) {
        showToast('请先登录管理员账号', 'warning');
        focusLoginForm();
        return;
    }

    showConfirm(`确定要删除关键词 "${keywordName}" 吗？`, '确认删除').then(confirmed => {
        if (!confirmed) return;

        const $btn = $(`.keyword-badge-user[data-id="${keywordId}"] .keyword-delete-btn`);
        setButtonLoading($btn, '删除中...');

        continueDeleteKeyword(keywordId, keywordName, $btn);
    });
    return;
};

function continueDeleteKeyword(keywordId, keywordName, $btn) {
    fetch(buildApiUrl(`api/keywords/${keywordId}`), {
        method: 'DELETE'
    })
        .then(async response => {
            const data = await response.json().catch(() => ({}));
            
            if (response.status === 401) {
                const error = new Error('AUTH_REQUIRED');
                error.code = 'AUTH_REQUIRED';
                throw error;
            }
            
            if (response.status === 403) {
                const error = new Error(data.message || data.error || '权限不足');
                error.code = 'PERMISSION_DENIED';
                error.message = data.message || data.error || '需要管理员权限';
                throw error;
            }
            
            return data;
        })
        .then(data => {
            if (data.success) {
                loadKeywords();
                loadKeywordsList();
                if (activeKeyword === keywordName) {
                    activeKeyword = '';
                    $('#search-input').val('');
                    $('.keyword-btn').removeClass('active');
                }
            } else {
                showToast('删除失败: ' + (data.error || data.message || '未知错误'), 'error');
            }
        })
        .catch(error => {
            console.error('删除关键词失败:', error);
            if (error.code === 'AUTH_REQUIRED') {
                showToast('登录状态已过期，请重新登录后再试。', 'warning');
                focusLoginForm();
                return;
            }
            if (error.code === 'PERMISSION_DENIED') {
                showToast(error.message || '需要管理员权限', 'warning');
                return;
            }
            showToast('删除失败: ' + (error.message || '请稍后重试'), 'error');
        })
        .finally(() => {
            if ($btn && $btn.length) {
                resetButtonLoading($btn);
            }
        });
}
