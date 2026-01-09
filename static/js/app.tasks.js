/**
 * 任务管理：触发爬虫、轮询状态
 */

const MAX_KEYWORDS_PER_TASK = 10;

function triggerDataRefresh(options = {}) {
    const { skipPasswordPrompt = false, keywords = null } = options;
    const sanitizedKeywords = Array.isArray(keywords)
        ? keywords.map(kw => (typeof kw === 'string' ? kw.trim() : '')).filter(kw => kw.length > 0)
        : [];
    const limitedKeywords = sanitizedKeywords.slice(0, MAX_KEYWORDS_PER_TASK);
    const isPartialRun = limitedKeywords.length > 0;
    const $btn = $('#refresh-btn');
    const $status = $('#task-status');

    const keywordsPayload = isPartialRun ? limitedKeywords : null;

    // 检查是否是管理员：管理员可以跳过刷新密码验证
    const isAdmin = !!(currentUser && currentUser.role === 'admin');
    
    // 如果不是管理员且未授权，需要输入刷新密码
    if (!isAdmin && !runPasswordAuthorized) {
        if (!skipPasswordPrompt) {
            promptForPassword(() =>
                triggerDataRefresh({
                    skipPasswordPrompt: true,
                    keywords: keywordsPayload
                })
            );
        }
        return;
    }

    fetch(buildApiUrl('api/task/status'))
        .then(response => response.json())
        .then(data => {
            if (data.running) {
                showToast('任务正在运行中，请勿重复触发！', 'warning');
                return;
            }

            const confirmTitle = isPartialRun ? '确认执行关键词刷新' : '确认刷新数据';
            const confirmMessage = isPartialRun
                ? `将仅刷新关键词 ${limitedKeywords.map(k => `“${k}”`).join('、')}，耗时更短。确认执行吗？`
                : '确定要刷新数据吗？这将执行所有爬虫任务，可能需要较长时间。';

            showConfirm(confirmMessage, confirmTitle).then(confirmed => {
                if (!confirmed) return;

                $btn.prop('disabled', true);
                $btn.html('<i class="fas fa-spinner fa-spin"></i> 启动中...');
                $status.html('<span class="text-info">启动中...</span>');

                fetch(buildApiUrl('api/task/run'), {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify(isPartialRun ? { keywords: limitedKeywords } : {})
                })
                    .then(async response => {
                        const data = await response.json().catch(() => ({}));
                        
                        if (response.status === 401) {
                            runPasswordAuthorized = false;
                            throw new Error(data.message || '需要输入刷新密码');
                        }
                        
                        if (!response.ok) {
                            // 400错误通常是参数错误或任务正在运行
                            const errorMsg = data.message || `HTTP错误: ${response.status}`;
                            throw new Error(errorMsg);
                        }
                        
                        return data;
                    })
                    .then(data => {
                        if (data.success) {
                            $status.html('<span class="text-info">已启动</span>');
                            checkTaskStatus();
                        } else {
                            $btn.prop('disabled', false);
                            $btn.html('<i class="fas fa-sync-alt"></i> 刷新数据');
                            $status.html('<span class="text-danger">' + (data.message || '启动失败') + '</span>');
                        }
                    })
                    .catch(error => {
                        console.error('启动任务失败:', error);
                        $btn.prop('disabled', false);
                        $btn.html('<i class="fas fa-sync-alt"></i> 刷新数据');
                        const errorMsg = error.message || '启动任务失败';
                        $status.html('<span class="text-danger">' + errorMsg + '</span>');
                        // 管理员不需要刷新密码，直接显示错误信息
                        const isAdmin = !!(currentUser && currentUser.role === 'admin');
                        if (!isAdmin && errorMsg.includes('刷新密码')) {
                            showToast(
                                '刷新数据功能需要正确的刷新密码。请确认密码无误，重新输入后再试。',
                                'warning',
                                5000
                            );
                            promptForPassword(() =>
                                triggerDataRefresh({
                                    skipPasswordPrompt: true,
                                    keywords: keywordsPayload
                                })
                            );
                        } else {
                            showToast(errorMsg, 'error');
                        }
                    });
            });
        })
        .catch(error => {
            console.error('检查任务状态失败:', error);
        });
}

function checkTaskStatus() {
    fetch(buildApiUrl('api/task/status'))
        .then(response => response.json())
        .then(data => {
            const $btn = $('#refresh-btn');
            const $status = $('#task-status');

            if (statusClearTimer) {
                clearTimeout(statusClearTimer);
                statusClearTimer = null;
            }

            if (data.running) {
                $btn.prop('disabled', true);
                $btn.html('<i class="fas fa-spinner fa-spin"></i> 运行中...');
                $status.html('<span class="text-info">运行中...</span>');
                lastStatusTime = null;
                statusShown = false;
            } else {
                $btn.prop('disabled', false);
                $btn.html('<i class="fas fa-sync-alt"></i> 刷新数据');

                const currentStatusTime = data.end_time || data.status;

                if (data.status === 'success') {
                    if (lastStatusTime !== currentStatusTime) {
                        lastStatusTime = currentStatusTime;
                        statusShown = true;
                        $status.html('<span class="text-success">已完成</span>');
                        dataCache.clear();
                        setTimeout(() => {
                            fetchSmsData(false);
                        }, 1000);
                        statusClearTimer = setTimeout(() => {
                            $status.html('');
                            statusClearTimer = null;
                            statusShown = false;
                        }, 3000);
                    } else if (!statusShown && !statusClearTimer && !$status.text().trim()) {
                        // status already cleared
                    }
                } else if (data.status === 'partial_success') {
                    if (lastStatusTime !== currentStatusTime) {
                        lastStatusTime = currentStatusTime;
                        statusShown = true;
                        const shortMessage = '部分成功';
                        $status.html('<span class="text-info">' + shortMessage + '</span>');
                        dataCache.clear();
                        setTimeout(() => {
                            fetchSmsData(false);
                        }, 1000);
                        statusClearTimer = setTimeout(() => {
                            $status.html('');
                            statusClearTimer = null;
                            statusShown = false;
                        }, 3000);
                    } else if (!statusShown && !statusClearTimer && !$status.text().trim()) {
                        // already cleared
                    }
                } else if (data.status === 'failed') {
                    if (lastStatusTime !== currentStatusTime) {
                        lastStatusTime = currentStatusTime;
                        statusShown = true;
                        const shortMessage = '执行失败';
                        $status.html('<span class="text-danger">' + shortMessage + '</span>');
                        statusClearTimer = setTimeout(() => {
                            $status.html('');
                            statusClearTimer = null;
                            statusShown = false;
                        }, 3000);
                    } else if (!statusShown && !statusClearTimer && !$status.text().trim()) {
                        // already cleared
                    }
                } else {
                    if (statusClearTimer) {
                        clearTimeout(statusClearTimer);
                        statusClearTimer = null;
                    }
                    $status.html('');
                    lastStatusTime = null;
                    statusShown = false;
                }
            }
        })
        .catch(error => {
            console.error('检查任务状态失败:', error);
        });
}
