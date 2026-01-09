/**
 * 数据加载 / UI 渲染 / 导入导出
 * 包含：
 *   - loadSources / updateSortButtons / fetchSmsData
 *   - showError / renderResults / renderPagination
 *   - importDataFromJson / exportToCSV
 */

function loadSources() {
    fetch(buildApiUrl('api/sources'))
        .then(response => response.json())
        .then(data => {
            if (data.error) {
                console.error('加载来源列表失败:', data.error);
                return;
            }

            const sourceSelect = $('#source-filter');
            sourceSelect.find('option:not(:first)').remove();

            data.sources.forEach(source => {
                sourceSelect.append(`<option value="${source}">${source}</option>`);
            });
        })
        .catch(error => {
            console.error('加载来源列表失败:', error);
        });
}

function updateSortButtons() {
    const $btn = $('#sort-order');
    if (sortOrder === 'desc') {
        $btn.html('<i class="fas fa-sort-amount-down"></i> 降序');
    } else {
        $btn.html('<i class="fas fa-sort-amount-up"></i> 升序');
    }
    $btn.addClass('active');
}

function fetchSmsData(useCache = true) {
    let query = $('#search-input').val().trim();
    if (!query && activeKeyword) {
        query = activeKeyword;
    }

    startDate = $('#start-date').val();
    endDate = $('#end-date').val();
    selectedSource = $('#source-filter').val();

    currentTokens = [];
    if (query) {
        currentTokens = query.split(/[\s,，、]+/).filter(Boolean);
        if (currentTokens.length > CONFIG.KEYWORD_MAX_COUNT) {
            showToast(
                `关键词数量不能超过 ${CONFIG.KEYWORD_MAX_COUNT} 个，当前有 ${currentTokens.length} 个。请减少关键词数量后重试。`,
                'warning',
                5000
            );
            currentTokens = currentTokens.slice(0, CONFIG.KEYWORD_MAX_COUNT);
            const limitedQuery = currentTokens.join(' ');
            $('#search-input').val(limitedQuery);
            query = limitedQuery;
        }
    }

    const cacheParams = {
        query: query,
        page: currentPage,
        per_page: CONFIG.PAGE_SIZE,
        sort_by: sortBy,
        order: sortOrder,
        start_date: startDate,
        end_date: endDate,
        source: selectedSource,
        mode: searchMode
    };
    const cacheKey = dataCache.generateKey(cacheParams);

    if (useCache) {
        const cachedData = dataCache.get(cacheKey);
        if (cachedData) {
            totalRecords = cachedData.total_records;
            $('#total-records').text(totalRecords);
            $('#last-updated').text(cachedData.last_updated);

            totalPages = cachedData.total_pages || 1;
            renderResults(cachedData.data, query);
            renderPagination();
            return;
        }
    }

    const resultsContainer = $('#results');
    resultsContainer.html('<div class="loading"><div class="spinner"></div></div>');

    const urlParams = new URLSearchParams({
        page: currentPage,
        per_page: CONFIG.PAGE_SIZE,
        sort_by: sortBy,
        order: sortOrder
    });

    if (query) {
        urlParams.append('q', query);
    }
    urlParams.append('mode', searchMode);

    if (startDate) {
        urlParams.append('start_date', startDate);
    }
    if (endDate) {
        urlParams.append('end_date', endDate);
    }

    if (selectedSource) {
        urlParams.append('source', selectedSource);
    }

    const apiEndpoint = query ? 'api/search' : 'api/sms';
    const requestUrl = `${apiEndpoint}?${urlParams.toString()}`;

    fetch(buildApiUrl(requestUrl))
        .then(response => {
            // 未登录时友好提示：不再只在控制台报错
            if (response.status === 401) {
                const resultsContainer = $('#results');
                resultsContainer.html(`
                    <div class="no-results auth-required">
                        <h3>请先登录后查看公告</h3>
                        <p class="auth-required-desc">
                            当前账号未登录或会话已过期，请先登录系统后再查看搜索结果。
                        </p>
                        <a class="btn btn-primary auth-required-btn" href="${buildUrl('login')}">
                            登录
                        </a>
                    </div>
                `);
                $('#total-records').text('0');
                $('#last-updated').text('未登录');
                // 直接返回，不进入后续 then 和 catch
                return null;
            }

            if (!response.ok) {
                throw new Error(`HTTP错误: ${response.status} ${response.statusText}`);
            }
            return response.json();
        })
        .then(data => {
            // 如果 data 为 null（401 情况），直接返回
            if (data === null) {
                return;
            }

            if (data.error) {
                showError(data.error);
                return;
            }

            if (useCache) {
                dataCache.set(cacheKey, data);
            }

            totalRecords = data.total_records;
            $('#total-records').text(totalRecords);
            $('#last-updated').text(data.last_updated);

            totalPages = data.total_pages || 1;
            renderResults(data.data, query);
            renderPagination();
        })
        .catch(error => {
            // 401 错误已经在上面处理了，这里只处理其他错误
            if (error.message && error.message.includes('未登录')) {
                return; // 401 已处理，不重复显示错误
            }
            console.error('API请求失败:', error);
            showError(`获取数据失败: ${error.message}`);
        });
}

function showError(message) {
    const resultsContainer = $('#results');
    resultsContainer.html(`
        <div class="no-results">
            <i class="fas fa-exclamation-triangle"></i>
            <h3>出错了</h3>
            <p>${message}</p>
            <button class="btn btn-primary retry-btn"><i class="fas fa-sync-alt"></i> 重试</button>
        </div>
    `);
    resultsContainer
        .find('.retry-btn')
        .off('click')
        .on('click', () => {
            fetchSmsData(false);
        });
}

function renderResults(results, query) {
    const resultsContainer = $('#results');

    if (results.length === 0) {
        resultsContainer.html(`
            <div class="no-results">
                <i class="fas fa-search"></i>
                <h3>未找到匹配的短信</h3>
                <p>请尝试使用其他关键词搜索</p>
            </div>
        `);
    } else {
        const fragment = document.createDocumentFragment();
        const tempDiv = document.createElement('div');

        results.forEach((sms, index) => {
            const smsIndex = (currentPage - 1) * CONFIG.PAGE_SIZE + index + 1;

            const safeTitle = escapeHtml(sms.title || '');
            let highlightedTitle = safeTitle;

            if (query && currentTokens.length > 0) {
                const sortedTokens = [...new Set(currentTokens)].sort(
                    (a, b) => b.length - a.length
                );
                sortedTokens.forEach(token => {
                    const escaped = token.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
                    const regex = new RegExp(`(${escaped})`, 'gi');
                    highlightedTitle = highlightedTitle.replace(
                        regex,
                        '<span class="highlight">$1</span>'
                    );
                });
            }

            const sourceInfo = sms.source
                ? `<span><i class="fas fa-globe"></i> 来源：${escapeHtml(sms.source)}</span>`
                : '';

            let keywordInfo = '';
            if (sms.keyword) {
                const keywords = sms.keyword.split(/[、，,\s]+/).filter(k => k.trim());
                if (keywords.length > 0) {
                    const uniqueKeywords = [...new Set(keywords.map(k => k.trim()).filter(k => k))];
                    const keywordText = uniqueKeywords.join('、');
                    keywordInfo = `<span><i class="fas fa-tag"></i> 关键词：${escapeHtml(keywordText)}</span>`;
                }
            }

            const isFavorited = typeof isSmsFavorited === 'function' ? isSmsFavorited(sms) : false;
            const favoriteBtnClass = `favorite-btn ${isFavorited ? 'favorited' : ''}`;
            const favoriteBtnIcon = isFavorited
                ? '<i class="fas fa-star"></i>'
                : '<i class="far fa-star"></i>';

            const smsItem = `
                <div class="sms-item">
                    <div class="sms-index">${smsIndex}</div>
                    <div class="sms-content">
                        <div class="sms-title">
                            <a href="${sms.url}" target="_blank" rel="noopener noreferrer">${highlightedTitle}</a>
                            <button
                                class="${favoriteBtnClass}"
                                type="button"
                                data-url="${sms.url}"
                                data-title="${safeTitle}"
                                data-time="${sms.time || ''}"
                                data-source="${sms.source ? escapeHtml(sms.source) : ''}"
                            >${favoriteBtnIcon}</button>
                        </div>
                        <div class="sms-meta">
                            <span><i class="far fa-clock"></i> 时间：${sms.time}</span>
                            ${sourceInfo}
                            ${keywordInfo}
                        </div>
                    </div>
                </div>
            `;

            tempDiv.innerHTML = smsItem;
            while (tempDiv.firstChild) {
                fragment.appendChild(tempDiv.firstChild);
            }
        });

        resultsContainer.empty();
        resultsContainer[0].appendChild(fragment);

        if (typeof syncFavoriteButtonsOnSearchPage === 'function') {
            syncFavoriteButtonsOnSearchPage();
        }
    }
}

function renderPagination() {
    const paginationContainer = $('#pagination');
    paginationContainer.empty();

    const firstPageItem = `
        <li class="page-item ${currentPage === 1 ? 'disabled' : ''}">
            <a class="page-link" href="#" data-page="1">首页</a>
        </li>
    `;
    paginationContainer.append(firstPageItem);

    const prevPage = currentPage - 1;
    const prevPageItem = `
        <li class="page-item ${currentPage === 1 ? 'disabled' : ''}">
            <a class="page-link" href="#" data-page="${prevPage}">上一页</a>
        </li>
    `;
    paginationContainer.append(prevPageItem);

    const visiblePages = 5;
    let startPage = Math.max(1, currentPage - Math.floor(visiblePages / 2));
    let endPage = startPage + visiblePages - 1;

    if (endPage > totalPages) {
        endPage = totalPages;
        startPage = Math.max(1, endPage - visiblePages + 1);
    }

    if (startPage > 1) {
        const ellipsis = `
            <li class="page-item disabled">
                <span class="page-link">...</span>
            </li>
        `;
        paginationContainer.append(ellipsis);
    }

    for (let i = startPage; i <= endPage; i++) {
        const pageItem = `
            <li class="page-item ${currentPage === i ? 'active' : ''}">
                <a class="page-link" href="#" data-page="${i}">${i}</a>
            </li>
        `;
        paginationContainer.append(pageItem);
    }

    if (endPage < totalPages) {
        const ellipsis = `
            <li class="page-item disabled">
                <span class="page-link">...</span>
            </li>
        `;
        paginationContainer.append(ellipsis);
    }

    const nextPage = currentPage + 1;
    const nextPageItem = `
        <li class="page-item ${currentPage === totalPages ? 'disabled' : ''}">
            <a class="page-link" href="#" data-page="${nextPage}">下一页</a>
        </li>
    `;
    paginationContainer.append(nextPageItem);

    const lastPageItem = `
        <li class="page-item ${currentPage === totalPages ? 'disabled' : ''}">
            <a class="page-link" href="#" data-page="${totalPages}">末页</a>
        </li>
    `;
    paginationContainer.append(lastPageItem);

    $('.page-link').click(function (e) {
        e.preventDefault();
        const page = parseInt($(this).data('page'));
        if (page >= 1 && page <= totalPages && page !== currentPage) {
            currentPage = page;
            fetchSmsData();
            $('html, body').animate(
                {
                    scrollTop: $('#results').offset().top - 20
                },
                300
            );
        }
    });
}

function importDataFromJson() {
    const $btn = $('#import-data-btn');
    const originalText = $btn.html();

    const importConfirmMsg =
        '确定要从 sms.json 导入数据到数据库吗？\n\n📋 说明：此操作会进行增量更新（不会清空现有数据）：\n• 如果数据已存在（基于URL），则更新该记录\n• 如果数据不存在，则新增该记录\n• 导入前会自动备份数据库（SQLite）\n\n⚠️ 注意：\n• 如果 sms.json 文件为空，导入会被跳过\n• 建议先运行爬虫任务生成数据，再导入\n• 导入过程中会进行数据验证、清洗和去重';
    showConfirm(importConfirmMsg, '确认导入数据').then(confirmed => {
        if (!confirmed) return;

        $btn.prop('disabled', true);
        $btn.html('<i class="fas fa-spinner fa-spin"></i> 导入中...');

        fetch(buildApiUrl('api/import'), {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        })
            .then(response => {
                if (!response.ok) {
                    return response.json().then(data => {
                        throw new Error(data.error || `HTTP错误: ${response.status}`);
                    });
                }
                return response.json();
            })
            .then(data => {
                if (data.success) {
                    showToast(
                        `数据导入成功！最后更新时间：${data.last_updated || '未知'}。将自动刷新数据列表...`,
                        'success',
                        4000
                    );
                    if (typeof dataCache !== 'undefined') {
                        dataCache.clear();
                    }
                    currentPage = 1;
                    fetchSmsData(false);

                    $btn.prop('disabled', false);
                    $btn.html(originalText);
                } else {
                    showToast(`数据导入失败：${data.error || '未知错误'}`, 'error');
                    $btn.prop('disabled', false);
                    $btn.html(originalText);
                }
            })
            .catch(error => {
                console.error('导入数据失败:', error);
                showToast(
                    `导入数据失败：${error.message || '网络错误，请稍后重试'}。提示：请确保 Flask 应用已重启，并且 sms.json 文件存在。`,
                    'error',
                    6000
                );
                $btn.prop('disabled', false);
                $btn.html(originalText);
            });
    });
}

function exportToCSV() {
    const $btn = $('#export-btn');
    const originalText = $btn.html();

    let query = $('#search-input').val().trim();
    if (!query && activeKeyword) {
        query = activeKeyword;
    }

    const params = new URLSearchParams();
    if (query) params.append('q', query);
    params.append('mode', searchMode);
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);
    if (selectedSource) params.append('source', selectedSource);

    $btn.prop('disabled', true);
    $btn.html('<i class="fas fa-spinner fa-spin"></i> 导出中...');

    const url = buildApiUrl(`api/export?${params.toString()}`);

    const timeoutPromise = new Promise((_, reject) => {
        setTimeout(() => {
            console.error('导出超时');
            reject(new Error('导出超时（超过30秒），数据量可能过大，请尝试缩小筛选范围'));
        }, 30000);
    });

    const fetchPromise = fetch(url).then(response => {
        if (!response.ok) {
            return response.text().then(text => {
                console.error('响应错误，内容:', text.substring(0, 200));
                try {
                    const data = JSON.parse(text);
                    throw new Error(data.error || `HTTP错误: ${response.status}`);
                } catch {
                    throw new Error(`HTTP错误: ${response.status} ${response.statusText}`);
                }
            });
        }
        return response.blob();
    });

    Promise.race([fetchPromise, timeoutPromise])
        .then(blob => {
            const downloadUrl = window.URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = downloadUrl;
            const timestamp = new Date()
                .toISOString()
                .slice(0, 19)
                .replace(/[:-]/g, '')
                .replace('T', '_');
            link.download = `招投标数据_${timestamp}.csv`;

            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);

            window.URL.revokeObjectURL(downloadUrl);
            $btn.prop('disabled', false);
            $btn.html(originalText);
        })
        .catch(error => {
            console.error('导出失败:', error);
            showToast(
                `导出失败：${error.message || '网络错误，请稍后重试'}。提示：请打开浏览器控制台（F12）查看详细错误信息。`,
                'error',
                6000
            );
            $btn.prop('disabled', false);
            $btn.html(originalText);
        });
}
