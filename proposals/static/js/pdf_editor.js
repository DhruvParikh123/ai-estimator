/**
 * Interactive PDF & Table Editor Studio Client Logic
 * Handles real-time document editing, adding/deleting table columns & rows,
 * cell value modifications, instant save with ReportLab recompilation, and live PDF preview.
 */

document.addEventListener('DOMContentLoaded', function () {
    const workspace = document.getElementById('pdfEditorWorkspace');
    if (!workspace) return;

    const proposalId = workspace.getAttribute('data-proposal-id');
    const csrfToken = workspace.getAttribute('data-csrf-token') || '';

    // Load initial sections data
    let sectionsData = [];
    try {
        const rawJson = document.getElementById('initialSectionsData')?.textContent || '[]';
        sectionsData = JSON.parse(rawJson);
    } catch (e) {
        console.error("Failed to parse initialSectionsData:", e);
        sectionsData = [];
    }

    // Load initial page-to-content mapping data
    let pageMappingData = {};
    try {
        const rawMap = document.getElementById('initialPageMappingData')?.textContent || '{}';
        pageMappingData = JSON.parse(rawMap);
    } catch (e) {
        console.error("Failed to parse initialPageMappingData:", e);
        pageMappingData = {};
    }

    let isDirty = false;
    let activeTargetTable = null; // { secIdx, blockIdx }

    const saveStatusChip = document.getElementById('saveStatusChip');
    const saveBtn = document.getElementById('savePdfChangesBtn');
    const sectionsContainer = document.getElementById('editorSectionsContainer');
    const sectionJumpSelect = document.getElementById('sectionJumpSelect');
    const metaEditCard = document.getElementById('metaEditCard');
    const tocEditCard = document.getElementById('tocEditCard');

    function markDirty() {
        isDirty = true;
        if (saveStatusChip) {
            saveStatusChip.className = 'chip chip-amber';
            saveStatusChip.innerHTML = '<svg class="svg-icon svg-icon-xs" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg> <span>Unsaved changes</span>';
        }
    }

    function markSaved() {
        isDirty = false;
        if (saveStatusChip) {
            saveStatusChip.className = 'chip chip-success';
            saveStatusChip.innerHTML = '<svg class="svg-icon svg-icon-xs" viewBox="0 0 24 24"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg> <span>Saved</span>';
        }
    }

    // =========================================================================
    // Render Sections & Interactive Tables
    // =========================================================================
    function renderEditor() {
        if (!sectionsContainer) return;
        sectionsContainer.innerHTML = '';

        if (!sectionsData || sectionsData.length === 0) {
            sectionsContainer.innerHTML = `
                <div class="editor-card" style="text-align: center; padding: 40px 20px;">
                    <svg class="svg-icon" viewBox="0 0 24 24" style="width: 48px; height: 48px; color: #94A3B8; margin-bottom: 12px;"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>
                    <h3 style="color: #3b0a3a; margin-bottom: 6px;">No Sections Found</h3>
                    <p style="color: #64748B;">Upload a PDF or add content to get started.</p>
                </div>
            `;
            return;
        }

        sectionsData.forEach((sec, secIdx) => {
            const secCard = document.createElement('div');
            secCard.className = 'editor-card section-card';
            secCard.id = `section_card_${secIdx}`;
            secCard.setAttribute('data-sec-idx', secIdx);

            // Section Header
            const secHeader = document.createElement('div');
            secHeader.className = 'section-header-row';
            secHeader.innerHTML = `
                <div class="section-title-wrapper">
                    <span class="section-badge">Section ${secIdx + 1}</span>
                    <input type="text" class="section-title-input" value="${escapeHtml(sec.title || '')}" data-sec-idx="${secIdx}" title="Edit Section Title">
                </div>
                <div class="section-meta-info">
                    <span class="text-muted" style="font-size: 0.82rem;">${(sec.blocks || []).length} content blocks</span>
                </div>
            `;
            secCard.appendChild(secHeader);

            // Blocks Container
            const blocksList = document.createElement('div');
            blocksList.className = 'section-blocks-list';

            (sec.blocks || []).forEach((block, bIdx) => {
                const bType = block.type || 'paragraph';

                if (bType === 'subheading') {
                    const blockDiv = document.createElement('div');
                    blockDiv.className = 'editor-block subheading-block';
                    blockDiv.setAttribute('data-sec-idx', secIdx);
                    blockDiv.setAttribute('data-block-idx', bIdx);
                    blockDiv.innerHTML = `
                        <div class="block-label">Subheading</div>
                        <input type="text" class="form-control block-input" value="${escapeHtml(block.text || '')}" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" data-field="text">
                    `;
                    blocksList.appendChild(blockDiv);

                } else if (bType === 'paragraph') {
                    const blockDiv = document.createElement('div');
                    blockDiv.className = 'editor-block paragraph-block';
                    blockDiv.setAttribute('data-sec-idx', secIdx);
                    blockDiv.setAttribute('data-block-idx', bIdx);
                    blockDiv.innerHTML = `
                        <div class="block-label">Paragraph Text</div>
                        <textarea class="form-control block-textarea" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" data-field="text" rows="3">${escapeHtml(block.text || block.content || '')}</textarea>
                    `;
                    blocksList.appendChild(blockDiv);

                } else if (bType === 'callout') {
                    const blockDiv = document.createElement('div');
                    blockDiv.className = 'editor-block callout-block';
                    blockDiv.setAttribute('data-sec-idx', secIdx);
                    blockDiv.setAttribute('data-block-idx', bIdx);
                    blockDiv.innerHTML = `
                        <div class="block-label">Callout Box</div>
                        <input type="text" class="form-control block-input" style="margin-bottom: 6px; font-weight: 700;" value="${escapeHtml(block.title || '')}" placeholder="Callout Title" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" data-field="title">
                        <textarea class="form-control block-textarea" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" data-field="text" rows="2" placeholder="Callout Content">${escapeHtml(block.text || '')}</textarea>
                    `;
                    blocksList.appendChild(blockDiv);

                } else if (bType === 'table') {
                    const tableCard = renderTableCard(secIdx, bIdx, block);
                    blocksList.appendChild(tableCard);
                }
            });

            secCard.appendChild(blocksList);
            sectionsContainer.appendChild(secCard);
        });

        attachInputListeners();
        filterLeftPaneForPage(previewCurrentPage);
    }

    // Render an individual Table Card
    function renderTableCard(secIdx, bIdx, block) {
        const tableCard = document.createElement('div');
        tableCard.className = 'editor-table-card';
        tableCard.id = `table_card_${secIdx}_${bIdx}`;
        tableCard.setAttribute('data-sec-idx', secIdx);
        tableCard.setAttribute('data-block-idx', bIdx);

        const headers = block.headers || [];
        const rows = block.rows || [];

        // Table Card Header with Action Buttons
        const cardHeader = document.createElement('div');
        cardHeader.className = 'table-card-header';
        cardHeader.innerHTML = `
            <div class="table-header-left">
                <svg class="svg-icon svg-icon-md" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><line x1="3" y1="9" x2="21" y2="9"></line><line x1="9" y1="21" x2="9" y2="9"></line></svg>
                <div>
                    <h4 class="table-title">Interactive Data Table</h4>
                    <span class="table-counts">${headers.length} Columns • ${rows.length} Rows</span>
                </div>
            </div>
            <div class="table-actions-group">
                <button type="button" class="btn btn-secondary btn-sm btn-add-col" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" title="Add a new column to this table">
                    <svg class="svg-icon svg-icon-sm" viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
                    <span>+ Add Column</span>
                </button>
                <button type="button" class="btn btn-secondary btn-sm btn-add-row" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" title="Add a new row to this table">
                    <svg class="svg-icon svg-icon-sm" viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
                    <span>+ Add Row</span>
                </button>
            </div>
        `;
        tableCard.appendChild(cardHeader);

        // Scrollable Table Container
        const tableResponsive = document.createElement('div');
        tableResponsive.className = 'table-responsive-wrapper';

        const table = document.createElement('table');
        table.className = 'editor-data-table';

        // Table Head
        const thead = document.createElement('thead');
        const headerRow = document.createElement('tr');
        
        // Row index th
        const numTh = document.createElement('th');
        numTh.className = 'th-idx';
        numTh.textContent = '#';
        headerRow.appendChild(numTh);

        // Dynamic Column Headers
        headers.forEach((h, colIdx) => {
            const th = document.createElement('th');
            th.className = 'th-editable';
            th.innerHTML = `
                <div class="th-content-wrapper">
                    <input type="text" class="th-input" value="${escapeHtml(h)}" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" data-col-idx="${colIdx}" placeholder="Column ${colIdx + 1}" title="Click to rename column">
                    <button type="button" class="btn-del-col" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" data-col-idx="${colIdx}" title="Delete Column">
                        ×
                    </button>
                </div>
            `;
            headerRow.appendChild(th);
        });

        // Actions column th
        const actTh = document.createElement('th');
        actTh.className = 'th-actions';
        actTh.textContent = 'Act';
        headerRow.appendChild(actTh);

        thead.appendChild(headerRow);
        table.appendChild(thead);

        // Table Body
        const tbody = document.createElement('tbody');
        rows.forEach((row, rowIdx) => {
            const tr = document.createElement('tr');

            // Row index cell
            const idxTd = document.createElement('td');
            idxTd.className = 'td-idx';
            idxTd.textContent = rowIdx + 1;
            tr.appendChild(idxTd);

            // Cells
            headers.forEach((_, colIdx) => {
                const cellVal = row[colIdx] !== undefined ? row[colIdx] : '';
                const td = document.createElement('td');
                td.className = 'td-editable';
                td.innerHTML = `
                    <textarea class="td-input" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" data-row-idx="${rowIdx}" data-col-idx="${colIdx}" rows="1">${escapeHtml(cellVal)}</textarea>
                `;
                tr.appendChild(td);
            });

            // Delete row action
            const actTd = document.createElement('td');
            actTd.className = 'td-actions';
            actTd.innerHTML = `
                <button type="button" class="btn-del-row" data-sec-idx="${secIdx}" data-block-idx="${bIdx}" data-row-idx="${rowIdx}" title="Delete Row">
                    ×
                </button>
            `;
            tr.appendChild(actTd);

            tbody.appendChild(tr);
        });

        table.appendChild(tbody);
        tableResponsive.appendChild(table);
        tableCard.appendChild(tableResponsive);

        return tableCard;
    }

    // Attach listeners for content changes and buttons
    function attachInputListeners() {
        // Section Title changes
        document.querySelectorAll('.section-title-input').forEach(input => {
            input.addEventListener('input', (e) => {
                const secIdx = parseInt(e.target.getAttribute('data-sec-idx'), 10);
                if (sectionsData[secIdx]) {
                    sectionsData[secIdx].title = e.target.value;
                    markDirty();
                }
            });
        });

        // Paragraph, subheading, callout changes
        document.querySelectorAll('.block-input, .block-textarea').forEach(input => {
            input.addEventListener('input', (e) => {
                const secIdx = parseInt(e.target.getAttribute('data-sec-idx'), 10);
                const blockIdx = parseInt(e.target.getAttribute('data-block-idx'), 10);
                const field = e.target.getAttribute('data-field') || 'text';
                if (sectionsData[secIdx]?.blocks?.[blockIdx]) {
                    sectionsData[secIdx].blocks[blockIdx][field] = e.target.value;
                    markDirty();
                }
            });
        });

        // Column Header changes
        document.querySelectorAll('.th-input').forEach(input => {
            input.addEventListener('input', (e) => {
                const secIdx = parseInt(e.target.getAttribute('data-sec-idx'), 10);
                const blockIdx = parseInt(e.target.getAttribute('data-block-idx'), 10);
                const colIdx = parseInt(e.target.getAttribute('data-col-idx'), 10);
                if (sectionsData[secIdx]?.blocks?.[blockIdx]?.headers) {
                    sectionsData[secIdx].blocks[blockIdx].headers[colIdx] = e.target.value;
                    markDirty();
                }
            });
        });

        // Cell value changes
        document.querySelectorAll('.td-input').forEach(input => {
            input.addEventListener('input', (e) => {
                const secIdx = parseInt(e.target.getAttribute('data-sec-idx'), 10);
                const blockIdx = parseInt(e.target.getAttribute('data-block-idx'), 10);
                const rowIdx = parseInt(e.target.getAttribute('data-row-idx'), 10);
                const colIdx = parseInt(e.target.getAttribute('data-col-idx'), 10);
                if (sectionsData[secIdx]?.blocks?.[blockIdx]?.rows?.[rowIdx]) {
                    sectionsData[secIdx].blocks[blockIdx].rows[rowIdx][colIdx] = e.target.value;
                    markDirty();
                }
            });
        });

        // Add Column buttons
        document.querySelectorAll('.btn-add-col').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const btnEl = e.currentTarget;
                const secIdx = parseInt(btnEl.getAttribute('data-sec-idx'), 10);
                const blockIdx = parseInt(btnEl.getAttribute('data-block-idx'), 10);
                openAddColumnModal(secIdx, blockIdx);
            });
        });

        // Add Row buttons
        document.querySelectorAll('.btn-add-row').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const btnEl = e.currentTarget;
                const secIdx = parseInt(btnEl.getAttribute('data-sec-idx'), 10);
                const blockIdx = parseInt(btnEl.getAttribute('data-block-idx'), 10);
                addRow(secIdx, blockIdx);
            });
        });

        // Delete Column buttons
        document.querySelectorAll('.btn-del-col').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const btnEl = e.currentTarget;
                const secIdx = parseInt(btnEl.getAttribute('data-sec-idx'), 10);
                const blockIdx = parseInt(btnEl.getAttribute('data-block-idx'), 10);
                const colIdx = parseInt(btnEl.getAttribute('data-col-idx'), 10);
                deleteColumn(secIdx, blockIdx, colIdx);
            });
        });

        // Delete Row buttons
        document.querySelectorAll('.btn-del-row').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const btnEl = e.currentTarget;
                const secIdx = parseInt(btnEl.getAttribute('data-sec-idx'), 10);
                const blockIdx = parseInt(btnEl.getAttribute('data-block-idx'), 10);
                const rowIdx = parseInt(btnEl.getAttribute('data-row-idx'), 10);
                deleteRow(secIdx, blockIdx, rowIdx);
            });
        });
    }

    // Listeners for Document Metadata fields
    ['metaDocTitle', 'metaClientName', 'metaVendorName'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.addEventListener('input', markDirty);
    });
    const metaStyleSelect = document.getElementById('metaProposalStyle');
    if (metaStyleSelect) metaStyleSelect.addEventListener('change', markDirty);

    // =========================================================================
    // Page Selection & Left-Side Content Synchronization
    // =========================================================================
    const tocItemsContainer = document.getElementById('tocItemsContainer');

    /**
     * Resolves which PDF page contains a given section index.
     */
    function findPageForSection(secIdx) {
        for (const [pStr, pData] of Object.entries(pageMappingData)) {
            if (pData && pData.sections && pData.sections.some(s => s.sec_idx === secIdx)) {
                return parseInt(pStr, 10);
            }
        }
        // Fallback: estimate page based on document layout (Page 1 = Cover, Page 2 = TOC, Page 3+ = Sections)
        return Math.min(secIdx + 3, getTotalPages());
    }

    /**
     * Renders the interactive Table of Contents card for Page 2.
     */
    function renderTocCard() {
        if (!tocItemsContainer) return;
        tocItemsContainer.innerHTML = '';

        if (!sectionsData || sectionsData.length === 0) {
            tocItemsContainer.innerHTML = '<p class="text-muted" style="padding: 12px 0;">No document sections found.</p>';
            return;
        }

        const listGroup = document.createElement('div');
        listGroup.className = 'toc-list-group';
        listGroup.style.display = 'flex';
        listGroup.style.flexDirection = 'column';
        listGroup.style.gap = '10px';

        sectionsData.forEach((sec, idx) => {
            const startPage = findPageForSection(idx);
            const item = document.createElement('div');
            item.className = 'toc-item-row';
            item.style.display = 'flex';
            item.style.alignItems = 'center';
            item.style.justifyContent = 'space-between';
            item.style.padding = '12px 16px';
            item.style.background = '#E4E9ED';
            item.style.border = '1px solid rgba(255, 255, 255, 0.7)';
            item.style.borderRadius = '12px';
            item.style.boxShadow = '2px 2px 6px #BEC5CB, -2px -2px 6px #FFFFFF';

            item.innerHTML = `
                <div style="display: flex; align-items: center; gap: 12px; flex: 1; min-width: 0;">
                    <span class="badge badge-purple" style="font-weight: 700; white-space: nowrap;">Sec ${idx + 1}</span>
                    <span style="font-weight: 600; color: #1E293B; font-size: 0.9rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${escapeHtml(sec.title || `Section ${idx + 1}`)}</span>
                </div>
                <div style="display: flex; align-items: center; gap: 10px; margin-left: 12px;">
                    <span class="badge badge-info" style="font-size: 0.82rem; white-space: nowrap;">Page ${startPage}</span>
                    <button type="button" class="btn btn-secondary btn-xs btn-jump-toc" data-target-page="${startPage}" title="Navigate to Page ${startPage}">
                        <span>Jump &amp; Edit &rarr;</span>
                    </button>
                </div>
            `;

            const btn = item.querySelector('.btn-jump-toc');
            if (btn) {
                btn.addEventListener('click', (e) => {
                    e.preventDefault();
                    goToPage(startPage, false);
                });
            }

            listGroup.appendChild(item);
        });

        tocItemsContainer.appendChild(listGroup);
    }

    /**
     * Filters the Left-Side Document Editor so only content belonging to pageNum is displayed.
     * Page 1 -> Shows Document Identity & Core Metadata (#metaEditCard)
     * Page 2 -> Shows Table of Contents Architecture (#tocEditCard)
     * Page 3+ -> Shows only the Sections and Blocks associated with that page
     */
    function filterLeftPaneForPage(pageNum) {
        const pageKey = String(pageNum);
        const pageConfig = pageMappingData[pageKey];

        // 1. Page 1: Metadata card
        const showMeta = pageConfig ? !!pageConfig.show_metadata : (pageNum === 1);
        if (metaEditCard) {
            metaEditCard.style.display = showMeta ? 'block' : 'none';
        }

        // 2. Page 2: Table of Contents card
        const showToc = pageConfig ? !!pageConfig.show_toc : (pageNum === 2);
        if (tocEditCard) {
            tocEditCard.style.display = showToc ? 'block' : 'none';
            if (showToc) {
                renderTocCard();
            }
        }

        // 3. Content Pages (Pages 3+): Filter Section Cards and individual blocks
        const pageSecs = (pageConfig && Array.isArray(pageConfig.sections)) ? pageConfig.sections : [];

        // If no explicit mapping in pageConfig but pageNum >= 3, fallback to sequential section estimation
        let activeSections = pageSecs;
        if ((!pageConfig || pageSecs.length === 0) && pageNum >= 3 && sectionsData.length > 0) {
            const estimatedSecIdx = Math.min(pageNum - 3, sectionsData.length - 1);
            activeSections = [{ sec_idx: estimatedSecIdx, block_indices: null }];
        }

        const visibleSecMap = new Map();
        activeSections.forEach(s => {
            visibleSecMap.set(s.sec_idx, Array.isArray(s.block_indices) ? new Set(s.block_indices) : null);
        });

        const secCards = sectionsContainer?.querySelectorAll('.section-card') || [];
        secCards.forEach(card => {
            const secIdx = parseInt(card.getAttribute('data-sec-idx'), 10);
            if (visibleSecMap.has(secIdx)) {
                card.style.display = 'block';
                const allowedBlocks = visibleSecMap.get(secIdx);
                const blockEls = card.querySelectorAll('.editor-block, .editor-table-card');
                blockEls.forEach(bEl => {
                    const bIdx = parseInt(bEl.getAttribute('data-block-idx'), 10);
                    if (!allowedBlocks || allowedBlocks.has(bIdx)) {
                        bEl.style.display = '';
                    } else {
                        bEl.style.display = 'none';
                    }
                });
            } else {
                card.style.display = 'none';
            }
        });

        // 4. Synchronize sectionJumpSelect dropdown to match active section on this page
        if (sectionJumpSelect) {
            if (activeSections.length > 0) {
                const primarySecIdx = activeSections[0].sec_idx;
                const targetVal = `section_card_${primarySecIdx}`;
                sectionJumpSelect.value = targetVal;
            } else {
                sectionJumpSelect.selectedIndex = -1;
            }
        }
    }

    // =========================================================================
    // Table Column & Row Operations
    // =========================================================================

    // Open Add Column Modal
    const addColModal = document.getElementById('addColumnModal');
    const newColInput = document.getElementById('newColumnNameInput');
    const confirmAddColBtn = document.getElementById('confirmAddColBtn');
    const cancelAddColBtn = document.getElementById('cancelAddColBtn');
    const closeAddColModalBtn = document.getElementById('closeAddColModalBtn');

    function openAddColumnModal(secIdx, blockIdx) {
        activeTargetTable = { secIdx, blockIdx };
        if (newColInput) {
            newColInput.value = '';
        }
        if (addColModal) {
            addColModal.style.display = 'flex';
            setTimeout(() => newColInput?.focus(), 50);
        }
    }

    function closeAddColumnModal() {
        if (addColModal) {
            addColModal.style.display = 'none';
        }
        activeTargetTable = null;
    }

    if (cancelAddColBtn) cancelAddColBtn.addEventListener('click', closeAddColumnModal);
    if (closeAddColModalBtn) closeAddColModalBtn.addEventListener('click', closeAddColumnModal);

    if (confirmAddColBtn) {
        confirmAddColBtn.addEventListener('click', () => {
            if (!activeTargetTable) return;
            const colName = newColInput?.value?.trim() || 'New Column';
            const { secIdx, blockIdx } = activeTargetTable;
            addColumn(secIdx, blockIdx, colName);
            closeAddColumnModal();
        });
    }

    if (newColInput) {
        newColInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                confirmAddColBtn?.click();
            } else if (e.key === 'Escape') {
                closeAddColumnModal();
            }
        });
    }

    function addColumn(secIdx, blockIdx, colName) {
        const tableBlock = sectionsData[secIdx]?.blocks?.[blockIdx];
        if (!tableBlock) return;

        if (!tableBlock.headers) tableBlock.headers = [];
        if (!tableBlock.rows) tableBlock.rows = [];

        tableBlock.headers.push(colName);
        tableBlock.rows.forEach(row => {
            row.push('');
        });

        markDirty();
        renderEditor();

        // Highlight modified table card
        const tableCard = document.getElementById(`table_card_${secIdx}_${blockIdx}`);
        if (tableCard) {
            tableCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        if (window.AppAlert) {
            AppAlert.toast(`Column "${colName}" added! Remember to click Save Changes.`, 'info');
        }
    }

    function deleteColumn(secIdx, blockIdx, colIdx) {
        const tableBlock = sectionsData[secIdx]?.blocks?.[blockIdx];
        if (!tableBlock || !tableBlock.headers) return;

        const colName = tableBlock.headers[colIdx] || `Column ${colIdx + 1}`;

        if (tableBlock.headers.length <= 1) {
            if (window.AppAlert) {
                AppAlert.warning('Cannot Delete Column', 'A table must contain at least one column.');
            } else {
                alert('A table must contain at least one column.');
            }
            return;
        }

        const confirmAction = () => {
            tableBlock.headers.splice(colIdx, 1);
            tableBlock.rows.forEach(row => {
                if (row.length > colIdx) {
                    row.splice(colIdx, 1);
                }
            });
            markDirty();
            renderEditor();
            if (window.AppAlert) {
                AppAlert.toast(`Column "${colName}" deleted.`, 'info');
            }
        };

        if (window.Swal) {
            Swal.fire({
                title: 'Delete Column?',
                text: `Are you sure you want to delete "${colName}" and all its cell data?`,
                icon: 'warning',
                showCancelButton: true,
                confirmButtonColor: '#D9535D',
                cancelButtonColor: '#524E5C',
                confirmButtonText: 'Yes, Delete'
            }).then(result => {
                if (result.isConfirmed) confirmAction();
            });
        } else {
            if (confirm(`Delete column "${colName}"?`)) confirmAction();
        }
    }

    function addRow(secIdx, blockIdx) {
        const tableBlock = sectionsData[secIdx]?.blocks?.[blockIdx];
        if (!tableBlock) return;

        if (!tableBlock.headers) tableBlock.headers = ['Item', 'Description'];
        if (!tableBlock.rows) tableBlock.rows = [];

        const newRow = new Array(tableBlock.headers.length).fill('');
        tableBlock.rows.push(newRow);

        markDirty();
        renderEditor();

        if (window.AppAlert) {
            AppAlert.toast(`New row added to table.`, 'info');
        }
    }

    function deleteRow(secIdx, blockIdx, rowIdx) {
        const tableBlock = sectionsData[secIdx]?.blocks?.[blockIdx];
        if (!tableBlock || !tableBlock.rows) return;

        tableBlock.rows.splice(rowIdx, 1);
        markDirty();
        renderEditor();

        if (window.AppAlert) {
            AppAlert.toast(`Row ${rowIdx + 1} deleted.`, 'info');
        }
    }

    // =========================================================================
    // Save Changes Handler
    // =========================================================================
    if (saveBtn) {
        saveBtn.addEventListener('click', async function () {
            saveBtn.disabled = true;
            saveBtn.innerHTML = `
                <svg class="svg-icon svg-icon-spin" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" stroke-dasharray="32" stroke-dashoffset="10"></circle></svg>
                <span>Saving & Compiling PDF...</span>
            `;

            const docTitle = document.getElementById('metaDocTitle')?.value?.trim();
            const clientName = document.getElementById('metaClientName')?.value?.trim();
            const vendorName = document.getElementById('metaVendorName')?.value?.trim();
            const proposalStyle = document.getElementById('metaProposalStyle')?.value;

            const payload = {
                title: docTitle,
                client_name: clientName,
                vendor_name: vendorName,
                proposal_style: proposalStyle,
                sections: sectionsData
            };

            try {
                const response = await fetch(`/proposals/${proposalId}/editor/save/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken
                    },
                    body: JSON.stringify(payload)
                });

                const data = await response.json();
                if (data.success) {
                    markSaved();
                    if (document.getElementById('docNameDisplay') && docTitle) {
                        document.getElementById('docNameDisplay').textContent = docTitle;
                    }

                    // Update total pages in preview
                    const totalPages = data.total_pages || 1;
                    const pageImage = document.getElementById('pdfPageImage');
                    if (pageImage) {
                        pageImage.setAttribute('data-total-pages', totalPages);
                    }
                    const topPages = document.getElementById('topTotalPages');
                    if (topPages) topPages.textContent = `${totalPages} Pages`;
                    const pageCountPill = document.getElementById('previewPageCountPill');
                    if (pageCountPill) pageCountPill.textContent = `${totalPages} Pages`;

                    if (data.page_mapping) {
                        pageMappingData = data.page_mapping;
                    }

                    // Rebuild thumbnails strip
                    const thumbStrip = document.getElementById('editorThumbStrip');
                    if (thumbStrip) {
                        thumbStrip.innerHTML = '';
                        const targetPage = Math.min(previewCurrentPage, totalPages);
                        for (let p = 1; p <= totalPages; p++) {
                            const item = document.createElement('div');
                            item.className = `thumb-item ${p === targetPage ? 'active' : ''}`;
                            item.setAttribute('data-page', p);
                            item.title = `Page ${p}`;
                            item.innerHTML = `<span>P${p}</span>`;
                            thumbStrip.appendChild(item);
                        }
                    }

                    // Refresh preview for current page with cache buster
                    goToPage(Math.min(previewCurrentPage, totalPages), true);

                    if (window.AppAlert) {
                        AppAlert.toast(data.message || 'Changes saved successfully!', 'success');
                    }
                } else {
                    if (window.AppAlert) {
                        AppAlert.error('Save Failed', data.error || 'Unknown error');
                    } else {
                        alert('Save Failed: ' + data.error);
                    }
                }
            } catch (err) {
                console.error("Save error:", err);
                if (window.AppAlert) {
                    AppAlert.error('Save Error', err.message);
                } else {
                    alert('Save Error: ' + err.message);
                }
            } finally {
                saveBtn.disabled = false;
                saveBtn.innerHTML = `
                    <svg class="svg-icon" viewBox="0 0 24 24"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"></path><polyline points="17 21 17 13 7 13 7 21"></polyline><polyline points="7 3 7 8 15 8"></polyline></svg>
                    <span>Save Changes</span>
                `;
            }
        });
    }

    // =========================================================================
    // PDF Preview Controls & Dynamic Page Navigation
    // =========================================================================
    const prevPageBtn = document.getElementById('prevPageBtn');
    const nextPageBtn = document.getElementById('nextPageBtn');
    const reloadPreviewBtn = document.getElementById('reloadPreviewBtn');
    const pageImage = document.getElementById('pdfPageImage');
    const pageIndicator = document.getElementById('previewPageIndicator');
    const loadingOverlay = document.getElementById('previewLoadingOverlay');
    const thumbStrip = document.getElementById('editorThumbStrip');

    let previewCurrentPage = 1;
    let previewRequestId = 0;

    function getTotalPages() {
        if (!pageImage) return 1;
        const total = parseInt(pageImage.getAttribute('data-total-pages') || '1', 10);
        return isNaN(total) || total < 1 ? 1 : total;
    }

    /**
     * Synchronizes UI indicators, Prev/Next disabled states, and active thumbnail highlights.
     * Guarantees that only ONE page button is highlighted at any time.
     */
    function syncNavigationUI(pageNum, totalPages) {
        // 1. Synchronize Live Document Page Indicator
        if (pageIndicator) {
            pageIndicator.textContent = `Page ${pageNum} of ${totalPages}`;
        }

        // 2. Synchronize Previous button (disabled and styled on Page 1)
        if (prevPageBtn) {
            const isFirst = pageNum <= 1;
            prevPageBtn.disabled = isFirst;
            prevPageBtn.classList.toggle('disabled', isFirst);
            prevPageBtn.setAttribute('aria-disabled', isFirst ? 'true' : 'false');
        }

        // 3. Synchronize Next button (disabled and styled on Last Page)
        if (nextPageBtn) {
            const isLast = pageNum >= totalPages;
            nextPageBtn.disabled = isLast;
            nextPageBtn.classList.toggle('disabled', isLast);
            nextPageBtn.setAttribute('aria-disabled', isLast ? 'true' : 'false');
        }

        // 4. Synchronize page buttons (P1, P2, P3...): exactly ONE active
        const allThumbs = document.querySelectorAll('#editorThumbStrip .thumb-item');
        let activeEl = null;
        allThumbs.forEach(t => {
            const p = parseInt(t.getAttribute('data-page'), 10);
            if (p === pageNum) {
                t.classList.add('active');
                activeEl = t;
            } else {
                t.classList.remove('active');
            }
        });

        // 5. Scroll the active page button smoothly into view inside the strip if overflowing
        if (activeEl && typeof activeEl.scrollIntoView === 'function' && thumbStrip && (thumbStrip.scrollWidth > thumbStrip.clientWidth || thumbStrip.scrollHeight > thumbStrip.clientHeight)) {
            activeEl.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
        }
    }

    /**
     * Navigates to target page, synchronizes UI immediately, and fetches high-res vector preview.
     * Prevents race conditions from overlapping image fetches.
     */
    function goToPage(targetPage, forceBustCache = false) {
        if (!pageImage) return;

        const total = getTotalPages();
        const clampedPage = Math.max(1, Math.min(targetPage, total));
        previewCurrentPage = clampedPage;

        // Immediate synchronization of UI controls and highlights
        syncNavigationUI(previewCurrentPage, total);
        pageImage.setAttribute('data-current-page', previewCurrentPage);

        // Synchronize Left-Side Document Editor with current page
        filterLeftPaneForPage(previewCurrentPage);

        // Track request sequence to prevent async race conditions
        const currentReqId = ++previewRequestId;

        if (loadingOverlay) {
            loadingOverlay.style.display = 'flex';
        }

        const cacheBuster = forceBustCache ? `&t=${Date.now()}` : `&t=${Date.now()}`;
        const freshUrl = `/proposals/${proposalId}/preview-page/${previewCurrentPage}/?dpi=150${cacheBuster}`;

        const imgLoader = new Image();
        imgLoader.onload = () => {
            if (currentReqId !== previewRequestId) return; // Stale response, ignore
            pageImage.src = freshUrl;
            if (loadingOverlay) loadingOverlay.style.display = 'none';
        };
        imgLoader.onerror = () => {
            if (currentReqId !== previewRequestId) return;
            if (loadingOverlay) loadingOverlay.style.display = 'none';
            pageImage.src = freshUrl; // Fallback direct assignment
        };
        imgLoader.src = freshUrl;
    }

    function jumpToPreviewPage(pageNum) {
        goToPage(pageNum, false);
    }

    function refreshPreview(pageNum) {
        goToPage(pageNum || previewCurrentPage, true);
    }

    // Previous Page Button
    if (prevPageBtn) {
        prevPageBtn.addEventListener('click', (e) => {
            e.preventDefault();
            if (previewCurrentPage > 1) {
                goToPage(previewCurrentPage - 1, false);
            }
        });
    }

    // Next Page Button
    if (nextPageBtn) {
        nextPageBtn.addEventListener('click', (e) => {
            e.preventDefault();
            const total = getTotalPages();
            if (previewCurrentPage < total) {
                goToPage(previewCurrentPage + 1, false);
            }
        });
    }

    // Reload / Refresh Preview Button
    if (reloadPreviewBtn) {
        reloadPreviewBtn.addEventListener('click', (e) => {
            e.preventDefault();
            refreshPreview(previewCurrentPage);
            if (window.AppAlert) AppAlert.toast('Preview refreshed.', 'info');
        });
    }

    // Robust Event Delegation on Thumbnails Strip (handles P1, P2, P3... and dynamically rebuilt strips)
    if (thumbStrip) {
        thumbStrip.addEventListener('click', (e) => {
            const item = e.target.closest('.thumb-item');
            if (!item) return;
            const pageNum = parseInt(item.getAttribute('data-page'), 10);
            if (!isNaN(pageNum) && pageNum >= 1) {
                goToPage(pageNum, false);
            }
        });
    }

    // Initialize on page load: ensure buttons & active states are perfectly synced
    const initialPage = parseInt(pageImage?.getAttribute('data-current-page') || '1', 10);
    previewCurrentPage = Math.max(1, Math.min(initialPage, getTotalPages()));
    syncNavigationUI(previewCurrentPage, getTotalPages());

    // =========================================================================
    // Section Jump Selector
    // =========================================================================
    if (sectionJumpSelect) {
        sectionJumpSelect.addEventListener('change', (e) => {
            const targetId = e.target.value;
            const match = targetId.match(/section_card_(\d+)/);
            if (match) {
                const secIdx = parseInt(match[1], 10);
                const targetPage = findPageForSection(secIdx);
                goToPage(targetPage, false);
            }
        });
    }

    // =========================================================================
    // Upload Existing PDF Modal
    // =========================================================================
    const openUploadModalBtn = document.getElementById('openUploadPdfModalBtn');
    const uploadModal = document.getElementById('uploadPdfModal');
    const closeUploadModalBtn = document.getElementById('closeUploadModalBtn');
    const modalCancelBtn = document.getElementById('modalCancelBtn');
    const modalSelectPdfBtn = document.getElementById('modalSelectPdfBtn');
    const pdfFileInput = document.getElementById('pdfFileInput');
    const modalDropZone = document.getElementById('modalDropZone');
    const modalSelectedFileInfo = document.getElementById('modalSelectedFileInfo');
    const modalStartUploadBtn = document.getElementById('modalStartUploadBtn');

    let selectedUploadFile = null;

    function openUploadModal() {
        if (uploadModal) uploadModal.style.display = 'flex';
    }

    function closeUploadModal() {
        if (uploadModal) uploadModal.style.display = 'none';
        selectedUploadFile = null;
        if (modalSelectedFileInfo) {
            modalSelectedFileInfo.style.display = 'none';
            modalSelectedFileInfo.textContent = '';
        }
        if (modalStartUploadBtn) modalStartUploadBtn.disabled = true;
    }

    if (openUploadModalBtn) openUploadModalBtn.addEventListener('click', openUploadModal);
    if (closeUploadModalBtn) closeUploadModalBtn.addEventListener('click', closeUploadModal);
    if (modalCancelBtn) modalCancelBtn.addEventListener('click', closeUploadModal);

    if (modalSelectPdfBtn && pdfFileInput) {
        modalSelectPdfBtn.addEventListener('click', () => pdfFileInput.click());
    }

    if (pdfFileInput) {
        pdfFileInput.addEventListener('change', (e) => {
            if (e.target.files && e.target.files[0]) {
                handleSelectedFile(e.target.files[0]);
            }
        });
    }

    if (modalDropZone) {
        ['dragenter', 'dragover'].forEach(name => {
            modalDropZone.addEventListener(name, (e) => {
                e.preventDefault();
                e.stopPropagation();
                modalDropZone.classList.add('dragover');
            });
        });
        ['dragleave', 'drop'].forEach(name => {
            modalDropZone.addEventListener(name, (e) => {
                e.preventDefault();
                e.stopPropagation();
                modalDropZone.classList.remove('dragover');
            });
        });
        modalDropZone.addEventListener('drop', (e) => {
            if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
                handleSelectedFile(e.dataTransfer.files[0]);
            }
        });
    }

    function handleSelectedFile(file) {
        if (!file.name.toLowerCase().endsWith('.pdf')) {
            if (window.AppAlert) AppAlert.error('Invalid File', 'Please select a valid .pdf file.');
            else alert('Please select a valid .pdf file.');
            return;
        }
        selectedUploadFile = file;
        if (modalSelectedFileInfo) {
            modalSelectedFileInfo.style.display = 'block';
            modalSelectedFileInfo.innerHTML = `📄 <b>Selected:</b> ${escapeHtml(file.name)} (${(file.size / 1024).toFixed(1)} KB)`;
        }
        if (modalStartUploadBtn) modalStartUploadBtn.disabled = false;
    }

    if (modalStartUploadBtn) {
        modalStartUploadBtn.addEventListener('click', async () => {
            if (!selectedUploadFile) return;

            modalStartUploadBtn.disabled = true;
            modalStartUploadBtn.innerHTML = `
                <svg class="svg-icon svg-icon-spin" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" stroke-dasharray="32" stroke-dashoffset="10"></circle></svg>
                <span>Parsing & Opening PDF...</span>
            `;

            const formData = new FormData();
            formData.append('pdf_file', selectedUploadFile);

            try {
                const response = await fetch('/api/pdf-editor/upload/', {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrfToken
                    },
                    body: formData
                });

                const data = await response.json();
                if (data.success && data.redirect_url) {
                    window.location.href = data.redirect_url;
                } else {
                    if (window.AppAlert) AppAlert.error('Upload Failed', data.error || 'Could not parse PDF');
                    else alert('Upload Failed: ' + data.error);
                    modalStartUploadBtn.disabled = false;
                    modalStartUploadBtn.textContent = 'Upload & Open in Editor';
                }
            } catch (err) {
                console.error("Upload error:", err);
                if (window.AppAlert) AppAlert.error('Upload Error', err.message);
                modalStartUploadBtn.disabled = false;
                modalStartUploadBtn.textContent = 'Upload & Open in Editor';
            }
        });
    }

    // Helper: Escape HTML
    function escapeHtml(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    // Initial render
    renderEditor();
});
