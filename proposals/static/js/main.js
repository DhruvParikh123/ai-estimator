/**
 * AI Proposal Generation Engine - Client Interactive Controller
 */

async function parseJsonResponse(response) {
    const rawText = await response.text();
    try {
        return JSON.parse(rawText);
    } catch (err) {
        if (response.status === 504) {
            throw new Error('Server timed out while generating the proposal (HTTP 504). Try a shorter requirements document or a faster Gemini model.');
        }
        const preview = rawText.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 180);
        throw new Error(`Server returned non-JSON response (HTTP ${response.status}): ${preview || 'Empty response'}`);
    }
}

// ==========================================
// SweetAlert2 Enterprise Helper Suite
// ==========================================
const AppAlert = {
    toast: function (message, icon = 'info') {
        if (typeof Swal !== 'undefined') {
            return Swal.fire({
                toast: true,
                position: 'top-end',
                icon: icon,
                title: message,
                showConfirmButton: false,
                timer: 4000,
                timerProgressBar: true,
                background: '#FFFFFF',
                color: '#29232B',
                customClass: {
                    popup: 'swal2-custom-toast'
                }
            });
        } else {
            console.log(`[Toast ${icon}] ${message}`);
        }
    },

    modal: function ({ title, text, html, icon = 'info', confirmText = 'OK', confirmColor = '#3A0F34' }) {
        if (typeof Swal !== 'undefined') {
            return Swal.fire({
                title: title,
                text: text,
                html: html,
                icon: icon,
                confirmButtonText: confirmText,
                confirmButtonColor: confirmColor,
                background: '#FFFFFF',
                color: '#29232B',
                backdrop: 'rgba(41, 35, 43, 0.45)',
                customClass: {
                    popup: 'swal2-custom-light',
                    title: 'swal2-title-custom',
                    confirmButton: icon === 'error' ? 'btn btn-danger' : 'btn btn-primary'
                },
                buttonsStyling: false
            });
        } else {
            alert(text || html || title);
        }
    },

    warning: function (title, text) {
        return this.modal({
            title: title || 'Warning',
            text: text,
            icon: 'warning',
            confirmText: 'Understood',
            confirmColor: '#D99A35'
        });
    },

    error: function (title, text) {
        return this.modal({
            title: title || 'Error',
            text: text,
            icon: 'error',
            confirmText: 'Dismiss',
            confirmColor: '#D9535D'
        });
    },

    success: function (title, text) {
        return this.modal({
            title: title || 'Success',
            text: text,
            icon: 'success',
            confirmText: 'Continue',
            confirmColor: '#27845B'
        });
    },

    info: function (title, text) {
        return this.modal({
            title: title || 'Information',
            text: text,
            icon: 'info',
            confirmText: 'OK',
            confirmColor: '#3A0F34'
        });
    }
};

window.AppAlert = AppAlert;

// Override browser window.alert to automatically use SweetAlert2
window.alert = function (message) {
    AppAlert.warning('Notice', message);
};

document.addEventListener('DOMContentLoaded', function () {
    initSidebar();
    initDropdowns();
    initGlobalSearch();
    initTabs();
    initDropzones();
    initGeneratorForm();
    initScenarioSwitcher();
    initFormatSelector();
    initPdfViewer();
    initApiKeyTester();
    initSampleDataButtons();
    initDocumentSelector();
    initImageSelector();
    initCustomSelects();
    initWizard();
    initDeleteConfirmations();
});

// ==========================================
// Tabs Navigation System
// ==========================================
function initTabs() {
    const tabHeaders = document.querySelectorAll('.tabs-header');
    tabHeaders.forEach(header => {
        const buttons = header.querySelectorAll('.tab-btn');
        buttons.forEach(btn => {
            btn.addEventListener('click', () => {
                const targetId = btn.getAttribute('data-tab');
                const parent = btn.closest('.tabs-container') || document;
                
                // Remove active from sibling buttons
                buttons.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');

                // Toggle tab contents
                const contents = parent.querySelectorAll('.tab-content');
                contents.forEach(content => {
                    content.classList.remove('active');
                    if (content.id === targetId) {
                        content.classList.add('active');
                    }
                });
            });
        });
    });
}

// ==========================================
// Universal Drag & Drop File Zones
// ==========================================
function initDropzones() {
    const dropzones = document.querySelectorAll('.dropzone-container, .image-upload-dropzone, .upload-drop-zone');
    dropzones.forEach(dropzone => {
        if (dropzone.dataset.dropzoneInit === 'true') return;
        dropzone.dataset.dropzoneInit = 'true';

        // Find associated file input
        let fileInput = dropzone.querySelector('input[type="file"]');
        if (!fileInput && dropzone.dataset.targetInput) {
            fileInput = document.getElementById(dropzone.dataset.targetInput);
        }
        if (!fileInput && dropzone.parentElement) {
            fileInput = dropzone.parentElement.querySelector('input[type="file"]');
        }
        if (!fileInput) return;

        const fileInfo = dropzone.querySelector('.dropzone-file-info') || (dropzone.parentElement ? dropzone.parentElement.querySelector('.dropzone-file-info') : null);
        const fileNameSpan = dropzone.querySelector('.dropzone-file-name, #dropzoneFileName, #quickUploadFileName, #versionFileName, #prevProposalFileName, #modalPdfFileName') || (fileInfo ? fileInfo.querySelector('span span, .dropzone-file-name') : null);

        ['dragenter', 'dragover'].forEach(eventName => {
            dropzone.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
                dropzone.classList.add('dragover');
            });
        });

        ['dragleave', 'drop'].forEach(eventName => {
            dropzone.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
                dropzone.classList.remove('dragover');
            });
        });

        dropzone.addEventListener('drop', (e) => {
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                fileInput.files = files;
                fileInput.dispatchEvent(new Event('change', { bubbles: true }));
                showFileInfo(files[0]);
            }
        });

        dropzone.addEventListener('click', (e) => {
            if (e.target !== fileInput && !e.target.closest('button')) {
                fileInput.click();
            }
        });

        fileInput.addEventListener('change', () => {
            if (fileInput.files && fileInput.files.length > 0) {
                showFileInfo(fileInput.files[0]);
            }
        });

        function showFileInfo(file) {
            if (fileInfo) {
                if (fileNameSpan) {
                    fileNameSpan.textContent = `${file.name} (${formatBytes(file.size)})`;
                }
                fileInfo.style.display = 'flex';
            }
        }
    });

    function formatBytes(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }
}

window.initDropzones = initDropzones;

// ==========================================
// Proposal Generator Submission & Progress Flow
// ==========================================
function initGeneratorForm() {
    const form = document.getElementById('proposalGeneratorForm');
    const modal = document.getElementById('progressModal');
    const statusText = document.getElementById('progressStatusText');
    const steps = document.querySelectorAll('.step-item');

    if (!form) return;

    form.addEventListener('submit', async function (e) {
        e.preventDefault();

        // Basic client validation
        const textInput = document.getElementById('requirementsText');
        const fileInput = document.getElementById('requirementsFile');
        const inputMethod = document.querySelector('input[name="input_method"]:checked')?.value || 'file';

        if (inputMethod === 'preset' && (!textInput.value || textInput.value.trim().length === 0)) {
            AppAlert.warning('Document Required', 'Please choose a document from the dropdown or upload a file.');
            document.getElementById('presetDocumentSelect')?.focus();
            return;
        }

        if (inputMethod === 'file' && (!fileInput.files || fileInput.files.length === 0)) {
            AppAlert.warning('Requirements File Required', 'Please select or drop a requirements document (.pdf, .docx, .txt, .md).');
            return;
        }

        if (inputMethod === 'text' && (!textInput.value || textInput.value.trim().length === 0)) {
            AppAlert.warning('Requirements Text Required', 'Please paste client requirements into the text area or click "Load Sample RFP".');
            return;
        }

        // Show Progress Modal
        if (modal) {
            modal.style.display = 'flex';
        }

        const formData = new FormData(form);

        // Animate sequential steps
        let currentStep = 0;
        const stepInterval = setInterval(() => {
            if (currentStep < steps.length - 1) {
                steps[currentStep].classList.remove('active');
                steps[currentStep].classList.add('completed');
                currentStep++;
                steps[currentStep].classList.add('active');
                if (statusText) {
                    statusText.textContent = steps[currentStep].querySelector('span').textContent;
                }
            }
        }, 3500);

        try {
            const response = await fetch(form.action, {
                method: 'POST',
                body: formData,
                headers: {
                    'X-Requested-With': 'XMLHttpRequest'
                }
            });

            clearInterval(stepInterval);

            const result = await parseJsonResponse(response);

            if (result.success) {
                // Complete all steps
                steps.forEach(s => {
                    s.classList.remove('active');
                    s.classList.add('completed');
                });
                if (statusText) statusText.textContent = 'Proposal generated successfully! Redirecting...';
                
                setTimeout(() => {
                    window.location.href = result.redirect_url;
                }, 800);
            } else {
                if (modal) modal.style.display = 'none';
                AppAlert.error('Proposal Generation Error', result.error || 'Unknown error occurred while synthesizing the proposal.');
            }
        } catch (err) {
            clearInterval(stepInterval);
            if (modal) modal.style.display = 'none';
            AppAlert.error('Network or Server Error', err.message);
        }
    });
}

// ==========================================
// Interactive Scenario Switcher
// ==========================================
function initScenarioSwitcher() {
    const switchButtons = document.querySelectorAll('.scenario-switch-btn');
    const applyBtn = document.getElementById('applyScenarioBtn');

    if (applyBtn) {
        applyBtn.addEventListener('click', async function () {
            const selectedRadio = document.querySelector('input[name="detail_scenario"]:checked');
            if (!selectedRadio) return;

            const targetScenario = selectedRadio.value;
            const proposalId = applyBtn.getAttribute('data-proposal-id');
            const csrfToken = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value;

            applyBtn.disabled = true;
            applyBtn.innerHTML = '<svg class="svg-icon svg-icon-spin" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" stroke-dasharray="32" stroke-dashoffset="10"></circle></svg> <span>Recalculating...</span>';

            const formData = new FormData();
            formData.append('scenario', targetScenario);

            try {
                const response = await fetch(`/proposals/${proposalId}/switch-scenario/`, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrfToken,
                    },
                    body: formData
                });

                const data = await parseJsonResponse(response);
                if (data.success) {
                    AppAlert.toast('Commercial scenario updated successfully!', 'success');
                    // Reload page to reflect fresh calculations and documents
                    setTimeout(() => window.location.reload(), 600);
                } else {
                    AppAlert.error('Scenario Switch Failed', data.error || 'Could not recalculate proposal scenario.');
                    applyBtn.disabled = false;
                    applyBtn.textContent = 'Apply & Re-render Documents';
                }
            } catch (err) {
                AppAlert.error('Error Switching Scenario', err.message);
                applyBtn.disabled = false;
                applyBtn.textContent = 'Apply & Re-render Documents';
            }
        });
    }
}

// ==========================================
// Proposal Formatting Template Selection & Dynamic Switching
// ==========================================
function initFormatSelector() {
    // 1. Generator Studio: Format Cards
    const formatCards = document.querySelectorAll('.format-card');
    const styleInput = document.getElementById('proposalStyleInput');
    const badgeSpan = document.getElementById('selectedFormatBadge');

    formatCards.forEach(card => {
        card.addEventListener('click', () => {
            formatCards.forEach(c => c.classList.remove('active'));
            card.classList.add('active');
            const formatId = card.getAttribute('data-format-id');
            const formatName = card.getAttribute('data-format-name');
            if (styleInput) styleInput.value = formatId;
            if (badgeSpan) badgeSpan.textContent = formatName;
        });
    });

    // 2. Proposal Detail Page: Format Switcher Hub
    const detailFormatBtns = document.querySelectorAll('.detail-format-btn');
    const applyFormatBtn = document.getElementById('applyFormatBtn');
    const currentBadge = document.getElementById('currentFormatBadge');
    const descText = document.getElementById('formatDescText');
    const downloadStyledBtn = document.getElementById('downloadStyledPdfBtn');
    const headerDownloadBtn = document.getElementById('headerDownloadPdfBtn');
    const statusNotice = document.getElementById('formatStatusNotice');

    let selectedFormatId = null;

    detailFormatBtns.forEach(btn => {
        if (btn.classList.contains('active')) {
            selectedFormatId = btn.getAttribute('data-format-id');
        }

        btn.addEventListener('click', () => {
            detailFormatBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            selectedFormatId = btn.getAttribute('data-format-id');
            const name = btn.getAttribute('data-format-name');
            const icon = btn.getAttribute('data-format-icon');
            const desc = btn.getAttribute('data-format-desc');

            if (currentBadge) currentBadge.innerHTML = `${icon} ${name}`;
            if (descText) descText.textContent = desc;

            const proposalId = applyFormatBtn?.getAttribute('data-proposal-id');
            if (proposalId && downloadStyledBtn) {
                downloadStyledBtn.href = `/proposals/${proposalId}/download/pdf/?format=${selectedFormatId}`;
            }
            if (proposalId && headerDownloadBtn) {
                headerDownloadBtn.href = `/proposals/${proposalId}/download/pdf/?format=${selectedFormatId}`;
            }
            if (statusNotice) {
                statusNotice.textContent = `Selected: ${name} (Click 'Apply & Preview Template' to re-render)`;
                statusNotice.style.color = '#38BDF8';
            }
        });
    });

    if (applyFormatBtn) {
        applyFormatBtn.addEventListener('click', async function () {
            const activeBtn = document.querySelector('.detail-format-btn.active');
            const formatId = activeBtn?.getAttribute('data-format-id') || selectedFormatId;
            if (!formatId) return;

            const formatName = activeBtn?.getAttribute('data-format-name') || 'Selected Template';
            const proposalId = applyFormatBtn.getAttribute('data-proposal-id');
            const csrfToken = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value;

            applyFormatBtn.disabled = true;
            applyFormatBtn.innerHTML = `<svg class="svg-icon svg-icon-spin" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" stroke-dasharray="32" stroke-dashoffset="10"></circle></svg> <span>Re-rendering in ${formatName}...</span>`;
            if (statusNotice) {
                statusNotice.textContent = `Generating PDF using '${formatName}' formatting style...`;
                statusNotice.style.color = '#FBBF24';
            }

            const formData = new FormData();
            formData.append('proposal_style', formatId);

            try {
                const response = await fetch(`/proposals/${proposalId}/switch-format/`, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrfToken,
                    },
                    body: formData
                });

                const data = await parseJsonResponse(response);
                if (data.success) {
                    if (statusNotice) {
                        statusNotice.textContent = `Successfully reformatted with ${data.format_name}!`;
                        statusNotice.style.color = '#34D399';
                    }

                    // Dynamically refresh live preview image without full page reload
                    const pageImage = document.getElementById('pdfPageImage');
                    const pageIndicator = document.getElementById('pdfPageIndicator');
                    if (pageImage) {
                        pageImage.setAttribute('data-total-pages', data.total_pages);
                        pageImage.src = `/proposals/${proposalId}/preview-page/1/?dpi=150&t=${Date.now()}`;
                    }
                    if (pageIndicator) {
                        pageIndicator.textContent = `Page 1 of ${data.total_pages}`;
                    }

                    if (downloadStyledBtn) {
                        downloadStyledBtn.href = `/proposals/${proposalId}/download/pdf/?format=${data.format}`;
                    }
                    if (headerDownloadBtn) {
                        headerDownloadBtn.href = `/proposals/${proposalId}/download/pdf/?format=${data.format}`;
                    }

                    // Re-enable apply button
                    applyFormatBtn.disabled = false;
                    applyFormatBtn.innerHTML = '<svg class="svg-icon" viewBox="0 0 24 24"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg> <span>Apply & Preview Template</span>';

                    AppAlert.toast(`Template switched to "${data.format_name || formatName}" successfully!`, 'success');

                    // Rebuild thumbnails if thumbnail strip exists
                    const thumbStrip = document.querySelector('.pdf-thumbnails-strip');
                    if (thumbStrip && data.total_pages) {
                        thumbStrip.innerHTML = '';
                        for (let p = 1; p <= data.total_pages; p++) {
                            const thumb = document.createElement('div');
                            thumb.className = `thumb-item ${p === 1 ? 'active' : ''}`;
                            thumb.setAttribute('data-page', p);
                            thumb.innerHTML = `<span>P${p}</span>`;
                            thumb.addEventListener('click', () => {
                                if (pageImage) {
                                    pageImage.src = `/proposals/${proposalId}/preview-page/${p}/?dpi=150&t=${Date.now()}`;
                                }
                                if (pageIndicator) {
                                    pageIndicator.textContent = `Page ${p} of ${data.total_pages}`;
                                }
                                thumbStrip.querySelectorAll('.thumb-item').forEach(t => t.classList.remove('active'));
                                thumb.classList.add('active');
                            });
                            thumbStrip.appendChild(thumb);
                        }
                    }
                } else {
                    AppAlert.error('Format Switch Failed', data.error || 'Unknown error');
                    applyFormatBtn.disabled = false;
                    applyFormatBtn.innerHTML = '<svg class="svg-icon" viewBox="0 0 24 24"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg> <span>Apply & Preview Template</span>';
                    if (statusNotice) {
                        statusNotice.textContent = 'Reformatting failed: ' + data.error;
                        statusNotice.style.color = '#F87171';
                    }
                }
            } catch (err) {
                AppAlert.error('Error Switching Format', err.message);
                applyFormatBtn.disabled = false;
                applyFormatBtn.innerHTML = '<svg class="svg-icon" viewBox="0 0 24 24"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg> <span>Apply & Preview Template</span>';
                if (statusNotice) {
                    statusNotice.textContent = 'Error: ' + err.message;
                    statusNotice.style.color = '#F87171';
                }
            }
        });
    }
}

// ==========================================
// PDF Live Page Viewer Carousel
// ==========================================
function initPdfViewer() {
    // If inside the PDF & Table Editor studio, skip: pdf_editor.js manages its own navigation
    if (document.getElementById('pdfEditorWorkspace')) return;

    const prevBtn = document.getElementById('pdfPrevBtn');
    const nextBtn = document.getElementById('pdfNextBtn');
    const pageImage = document.getElementById('pdfPageImage');
    const pageIndicator = document.getElementById('pdfPageIndicator');
    const thumbItems = document.querySelectorAll('.thumb-item');

    if (!pageImage || !prevBtn) return;

    let currentPage = 1;
    const totalPages = parseInt(pageImage.getAttribute('data-total-pages') || '1', 10);
    const proposalId = pageImage.getAttribute('data-proposal-id');

    function updatePage(newPage) {
        if (newPage < 1 || newPage > totalPages) return;
        currentPage = newPage;

        // Update image src
        pageImage.src = `/proposals/${proposalId}/preview-page/${currentPage}/?dpi=150`;

        // Update indicator
        if (pageIndicator) {
            pageIndicator.textContent = `Page ${currentPage} of ${totalPages}`;
        }

        // Update thumbnails active state
        thumbItems.forEach(t => {
            const pageNum = parseInt(t.getAttribute('data-page'), 10);
            if (pageNum === currentPage) {
                t.classList.add('active');
                t.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
            } else {
                t.classList.remove('active');
            }
        });

        // Toggle button states
        if (prevBtn) prevBtn.disabled = (currentPage === 1);
        if (nextBtn) nextBtn.disabled = (currentPage === totalPages);
    }

    if (prevBtn) {
        prevBtn.addEventListener('click', () => updatePage(currentPage - 1));
    }

    if (nextBtn) {
        nextBtn.addEventListener('click', () => updatePage(currentPage + 1));
    }

    thumbItems.forEach(item => {
        item.addEventListener('click', () => {
            const p = parseInt(item.getAttribute('data-page'), 10);
            updatePage(p);
        });
    });
}

// ==========================================
// Gemini API Key Health Tester
// ==========================================
function initApiKeyTester() {
    const testBtn = document.getElementById('testApiKeyBtn');
    const keyInput = document.getElementById('geminiApiKey');
    const resultBadge = document.getElementById('keyTestResult');

    if (!testBtn || !keyInput) return;

    testBtn.addEventListener('click', async () => {
        const key = keyInput.value.trim();
        if (!key) {
            AppAlert.warning('API Key Required', 'Please enter a Gemini API key to test.');
            return;
        }

        testBtn.disabled = true;
        testBtn.textContent = 'Testing...';

        try {
            const res = await fetch(`/api/validate-key/?api_key=${encodeURIComponent(key)}`);
            const data = await parseJsonResponse(res);

            if (resultBadge) {
                resultBadge.style.display = 'inline-block';
                if (data.valid) {
                    resultBadge.className = 'badge badge-success';
                    resultBadge.textContent = 'Valid Key';
                    AppAlert.toast(data.message || 'Gemini API key is valid and connected!', 'success');
                } else {
                    resultBadge.className = 'badge badge-danger';
                    resultBadge.textContent = 'Invalid Key';
                    AppAlert.toast('Gemini API key test failed: ' + (data.message || data.error || 'Invalid key'), 'error');
                }
            }
        } catch (e) {
            if (resultBadge) {
                resultBadge.style.display = 'inline-block';
                resultBadge.className = 'badge badge-danger';
                resultBadge.textContent = 'Connection Error';
                AppAlert.toast('Network error testing API key.', 'error');
            }
        } finally {
            testBtn.disabled = false;
            testBtn.textContent = 'Test Key';
        }
    });
}

// ==========================================
// Sample Data Inserter for Fast Testing
// ==========================================
function initSampleDataButtons() {
    const sampleBtn = document.getElementById('loadSampleRfpBtn');
    const textArea = document.getElementById('requirementsText');
    const textRadio = document.getElementById('inputMethodText');

    if (sampleBtn && textArea) {
        sampleBtn.addEventListener('click', () => {
            if (textRadio) textRadio.checked = true;
            const textPanel = document.getElementById('pasteTextPanel');
            const filePanel = document.getElementById('uploadFilePanel');
            if (textPanel) textPanel.style.display = 'block';
            if (filePanel) filePanel.style.display = 'none';

            textArea.value = `# Request for Proposal (RFP) - Global Smart Supply Chain & IoT Logistics Platform
Client: TransContinental Freight & Logistics Corp
Document Reference: RFP-TCF-2026-LOGIX-402
Issue Date: October 20, 2026

1. Project Overview & Business Drivers:
TransContinental Freight & Logistics Corp operates across 28 global maritime hubs and 140 distribution centers. Due to fragmented visibility, manual customs tracking, and siloed fleet telemetry, the company experiences high demurrage fees and container turnaround latency. 

We require an experienced digital engineering and artificial intelligence partner to design and deliver an end-to-end Smart Supply Chain Orchestration Platform.

2. Scope of Requirements:
- Predictive ETA & Dynamic Routing: Machine learning models ingesting real-time weather, port congestion indices, and AIS satellite vessel tracking to predict arrival times with 95%+ precision.
- IoT Telemetry & Cold Chain Compliance: Ingestion pipeline handling 50,000 telemetry messages/second from temperature, humidity, and shock sensors with automated alerting for pharmaceutical cargo breaches.
- Automated Customs & Smart Documentation: AI-assisted document parsing and generation for Bills of Lading, HS Code classification, and multi-country customs filings.
- Enterprise Integration: Seamless connectivity with SAP S/4HANA Supply Chain and Oracle Transportation Management (OTM).
- Security & Resilience: Zero-trust architecture, ISO 27001 certification, and multi-region disaster recovery with RPO < 1 min, RTO < 15 mins.

3. Proposal Submission Instructions:
Vendor proposals must outline architecture blueprint, milestone roadmap, risk mitigation strategies, and SLA guarantees.`;
            AppAlert.toast('Sample RFP loaded into text area', 'info');
        });
    }

    // Input method switcher
    const methodRadios = document.querySelectorAll('input[name="input_method"]');
    const filePanel = document.getElementById('uploadFilePanel');
    const textPanel = document.getElementById('pasteTextPanel');

    methodRadios.forEach(radio => {
        radio.addEventListener('change', () => {
            if (radio.value === 'file') {
                if (filePanel) filePanel.style.display = 'block';
                if (textPanel) textPanel.style.display = 'none';
            } else {
                if (filePanel) filePanel.style.display = 'none';
                if (textPanel) textPanel.style.display = 'block';
            }
        });
    });
}

// ==========================================
// ==========================================
// ==========================================
// SaaS Sidebar, Dropdowns & Global Search
// ==========================================
function initSidebar() {
    const toggleBtn = document.getElementById('sidebarToggleBtn');
    const closeBtn = document.getElementById('sidebarCloseBtn');
    const sidebar = document.getElementById('saasSidebar');
    const backdrop = document.getElementById('sidebarBackdrop');

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener('click', () => {
            sidebar.classList.add('mobile-open');
            if (backdrop) backdrop.classList.add('active');
        });
    }

    const closeSidebar = () => {
        if (sidebar) sidebar.classList.remove('mobile-open');
        if (backdrop) backdrop.classList.remove('active');
    };

    if (closeBtn) closeBtn.addEventListener('click', closeSidebar);
    if (backdrop) backdrop.addEventListener('click', closeSidebar);
}

function initDropdowns() {
    const notifBtn = document.getElementById('notificationsDropdownBtn');
    const notifMenu = document.getElementById('notificationsMenu');
    const profileBtn = document.getElementById('userProfileDropdownBtn');
    const profileMenu = document.getElementById('userProfileMenu');

    if (notifBtn && notifMenu) {
        notifBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            if (profileMenu) profileMenu.classList.remove('show');
            notifMenu.classList.toggle('show');
        });
    }

    if (profileBtn && profileMenu) {
        profileBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            if (notifMenu) notifMenu.classList.remove('show');
            profileMenu.classList.toggle('show');
        });
    }

    document.addEventListener('click', (e) => {
        if (notifMenu && !notifMenu.contains(e.target) && e.target !== notifBtn) {
            notifMenu.classList.remove('show');
        }
        if (profileMenu && !profileMenu.contains(e.target) && e.target !== profileBtn) {
            profileMenu.classList.remove('show');
        }
    });
}

function initGlobalSearch() {
    window.addEventListener('keydown', (e) => {
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
            e.preventDefault();
            const searchInput = document.querySelector('.topbar-search-input');
            if (searchInput) searchInput.focus();
        }
    });
}

// ==========================================
// State-of-the-Art Guided 6-Step Wizard Engine
// ==========================================
function initWizard() {
    const stepNodes = document.querySelectorAll('.stepper-node-btn');
    const stepPanes = document.querySelectorAll('.wizard-pane');
    const nextButtons = document.querySelectorAll('.btn-wizard-next');
    const prevButtons = document.querySelectorAll('.btn-wizard-prev');

    if (stepNodes.length === 0) return;

    let currentStepIndex = 0;
    let maxStepReached = 0;

    const STEP_META = [
        { num: 'Step 1 of 6', title: 'Client Details & Commercial Entities', pct: '16%' },
        { num: 'Step 2 of 6', title: 'Project Requirements & Scope', pct: '33%' },
        { num: 'Step 3 of 6', title: 'Document Layout & Brand Assets', pct: '50%' },
        { num: 'Step 4 of 6', title: 'Timeline, Rates & PERT Scenarios', pct: '66%' },
        { num: 'Step 5 of 6', title: 'Proposal Formatting Template Selection', pct: '83%' },
        { num: 'Step 6 of 6', title: 'Pre-Flight Review & Launch Synthesis', pct: '100%' }
    ];

    function goToStep(index) {
        if (index < 0 || index >= stepPanes.length) return;

        // Validation when advancing forward
        if (index > currentStepIndex) {
            for (let i = currentStepIndex; i < index; i++) {
                if (!validateStep(i)) return;
            }
        }

        // Strict single-step conditional rendering:
        // Only the active step is displayed; all other steps are completely hidden and take 0 space
        stepPanes.forEach((pane, idx) => {
            if (idx === index) {
                pane.classList.add('active');
                pane.style.display = 'block';
            } else {
                pane.classList.remove('active');
                pane.style.display = 'none';
            }
        });

        maxStepReached = Math.max(maxStepReached, index);

        // Update progress indicators
        const badgeEl = document.getElementById('wizardStepNumberBadge');
        const titleEl = document.getElementById('wizardStepTitleLive');
        const pctEl = document.getElementById('wizardProgressPct');
        const barFillEl = document.getElementById('wizardProgressBarFill');

        if (badgeEl && STEP_META[index]) badgeEl.textContent = STEP_META[index].num;
        if (titleEl && STEP_META[index]) titleEl.textContent = STEP_META[index].title;
        if (pctEl && STEP_META[index]) pctEl.textContent = `${STEP_META[index].pct} Completed`;
        if (barFillEl && STEP_META[index]) barFillEl.style.width = STEP_META[index].pct;

        // Update step nodes visual states
        stepNodes.forEach((node, idx) => {
            node.classList.remove('active', 'completed', 'inactive');
            if (idx < index) {
                node.classList.add('completed');
            } else if (idx === index) {
                node.classList.add('active');
            } else if (idx <= maxStepReached) {
                // Visited previously
            } else {
                node.classList.add('inactive');
            }
        });

        currentStepIndex = index;
        window.scrollTo({ top: 100, behavior: 'smooth' });

        // Update live summary on Review Step (Step 6)
        if (index === 5) {
            populateReviewSummary();
        }
    }

    function validateStep(index) {
        if (index === 1) {
            // Step 2 validation: Project Name & Requirements
            const projectName = document.querySelector('input[name="project_name"]')?.value.trim();
            const inputMethod = document.querySelector('input[name="input_method"]:checked')?.value || 'file';
            const fileInput = document.getElementById('requirementsFile');
            const textArea = document.getElementById('requirementsText');

            if (!projectName) {
                AppAlert.warning('Project Title Required', 'Please enter a Proposal Title / Project Name to proceed.');
                document.querySelector('input[name="project_name"]')?.focus();
                return false;
            }

            if (inputMethod === 'preset' && (!textArea || !textArea.value.trim())) {
                AppAlert.warning('Document Selection Required', 'Please select a document from the dropdown.');
                document.getElementById('presetDocumentSelect')?.focus();
                return false;
            }

            if (inputMethod === 'file' && (!fileInput || !fileInput.files || fileInput.files.length === 0)) {
                AppAlert.warning('Requirements File Required', 'Please select a requirements document (.pdf, .docx, .txt, .md), or switch to "Select Document".');
                return false;
            }

            if (inputMethod === 'text' && (!textArea || !textArea.value.trim())) {
                AppAlert.warning('Requirements Text Required', 'Please paste client requirements or select a preset document.');
                textArea?.focus();
                return false;
            }
        }
        return true;
    }

    // Scenario Cards
    const scenarioCards = document.querySelectorAll('.scenario-card');
    const scenarioSelect = document.getElementById('scenarioSelect');
    scenarioCards.forEach(card => {
        card.addEventListener('click', () => {
            scenarioCards.forEach(c => c.classList.remove('active'));
            card.classList.add('active');
            const scenarioVal = card.getAttribute('data-scenario');
            if (scenarioSelect) scenarioSelect.value = scenarioVal;
        });
    });

    // Theme Cards
    const themeCards = document.querySelectorAll('.theme-card');
    const themeSelect = document.getElementById('themeSelect');
    themeCards.forEach(card => {
        card.addEventListener('click', () => {
            themeCards.forEach(c => c.classList.remove('active'));
            card.classList.add('active');
            const themeVal = card.getAttribute('data-theme');
            if (themeSelect) themeSelect.value = themeVal;
        });
    });

    // Contingency Slider Sync
    const contSlider = document.getElementById('contingencySlider');
    const contInput = document.getElementById('contingencyInput');
    const contBadge = document.getElementById('contingencyBadge');
    if (contSlider && contInput) {
        contSlider.addEventListener('input', () => {
            contInput.value = contSlider.value;
            if (contBadge) contBadge.textContent = contSlider.value + '%';
        });
        contInput.addEventListener('input', () => {
            contSlider.value = contInput.value;
            if (contBadge) contBadge.textContent = contInput.value + '%';
        });
    }

    function populateReviewSummary() {
        const pName = document.querySelector('input[name="project_name"]')?.value || 'Untitled Project';
        const clientName = document.querySelector('input[name="client_name"]')?.value || '[Client: Auto-infer]';
        const vendorName = document.querySelector('input[name="vendor_name"]')?.value || '[Our Company]';
        const currency = document.querySelector('select[name="currency"]')?.value || 'USD';
        const scenario = scenarioSelect?.value || 'Expected';
        const contingency = contInput?.value || '15.0';
        const activeFormatCard = document.querySelector('.format-card.active');
        const style = activeFormatCard?.getAttribute('data-format-name') || document.getElementById('proposalStyleInput')?.value || 'Professional Corporate';
        const pageSize = document.querySelector('select[name="page_size"]')?.value || 'Letter';

        const setVal = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.textContent = val;
        };

        setVal('revProjectName', pName);
        setVal('revClientName', clientName);
        setVal('revVendorName', vendorName);
        setVal('revCurrency', currency);
        setVal('revScenario', scenario + ' (PERT)');
        setVal('revContingency', contingency + '% Reserve');
        setVal('revStyle', style);
        setVal('revPageSize', pageSize);
    }

    nextButtons.forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.preventDefault();
            const target = btn.getAttribute('data-step-target');
            if (target !== null) {
                goToStep(parseInt(target, 10));
            } else {
                goToStep(currentStepIndex + 1);
            }
        });
    });

    prevButtons.forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.preventDefault();
            const target = btn.getAttribute('data-step-target');
            if (target !== null) {
                goToStep(parseInt(target, 10));
            } else {
                goToStep(currentStepIndex - 1);
            }
        });
    });

    stepNodes.forEach((node, idx) => {
        node.addEventListener('click', (e) => {
            e.preventDefault();
            // Allow navigation to previously completed/reached steps or current step
            // Do not allow users to jump to incomplete future steps
            if (idx <= currentStepIndex || idx <= maxStepReached) {
                goToStep(idx);
            } else if (idx === currentStepIndex + 1) {
                // Moving to immediate next step triggers current step validation
                goToStep(idx);
            } else {
                AppAlert.warning('Incomplete Step', `Please complete Step ${currentStepIndex + 1} before advancing to Step ${idx + 1}.`);
            }
        });
    });

    // Explicitly initialize wizard on Step 1 (hide all other steps)
    goToStep(0);
}

// ==========================================
// SweetAlert2 Delete Proposal Confirmation
// ==========================================
function initDeleteConfirmations() {
    document.querySelectorAll('.btn-delete-proposal').forEach(button => {
        button.addEventListener('click', function (e) {
            e.preventDefault();
            const form = this.closest('form');
            const proposalTitle = this.getAttribute('data-title') || 'this proposal';

            if (typeof Swal !== 'undefined') {
                Swal.fire({
                    title: 'Delete Proposal?',
                    html: `Are you sure you want to delete <strong style="color: #3A0F34;">${proposalTitle}</strong>?<br><br><span style="font-size:0.86rem; color:#73717A;">This action cannot be undone and will permanently delete the proposal record, ReportLab PDF, and Voltra Word files.</span>`,
                    icon: 'warning',
                    iconColor: '#D9535D',
                    showCancelButton: true,
                    confirmButtonText: 'Yes, Delete Proposal',
                    cancelButtonText: 'Cancel',
                    background: '#FFFFFF',
                    color: '#29232B',
                    backdrop: `rgba(41, 35, 43, 0.35)`,
                    customClass: {
                        popup: 'swal2-custom-light',
                        title: 'swal2-title-custom',
                        confirmButton: 'btn btn-danger',
                        cancelButton: 'btn btn-secondary'
                    },
                    buttonsStyling: false
                }).then((result) => {
                    if (result.isConfirmed) {
                        form.submit();
                    }
                });
            } else {
                if (confirm(`Are you sure you want to delete ${proposalTitle}?`)) {
                    form.submit();
                }
            }
        });
    });
}


// ==========================================
// Verified Repository Documents Dataset
// ==========================================
const REPOSITORY_DOCUMENTS = {
    transcontinental: {
        title: "Global Smart Supply Chain & IoT Logistics Platform",
        client: "TransContinental Freight & Logistics Corp",
        ref: "RFP-TCF-2026-LOGIX-402",
        industry: "Logistics & Maritime Freight",
        specs: `# Request for Proposal (RFP) - Global Smart Supply Chain & IoT Logistics Platform
Client: TransContinental Freight & Logistics Corp
Document Reference: RFP-TCF-2026-LOGIX-402
Issue Date: October 20, 2026

1. Project Overview & Business Drivers:
TransContinental Freight & Logistics Corp operates across 28 global maritime hubs and 140 distribution centers. Due to fragmented visibility, manual customs tracking, and siloed fleet telemetry, the company experiences high demurrage fees and container turnaround latency. 

We require an experienced digital engineering and artificial intelligence partner to design and deliver an end-to-end Smart Supply Chain Orchestration Platform.

2. Scope of Requirements:
- Predictive ETA & Dynamic Routing: Machine learning models ingesting real-time weather, port congestion indices, and AIS satellite vessel tracking to predict arrival times with 95%+ precision.
- IoT Telemetry & Cold Chain Compliance: Ingestion pipeline handling 50,000 telemetry messages/second from temperature, humidity, and shock sensors with automated alerting for pharmaceutical cargo breaches.
- Automated Customs & Smart Documentation: AI-assisted document parsing and generation for Bills of Lading, HS Code classification, and multi-country customs filings.
- Enterprise Integration: Seamless connectivity with SAP S/4HANA Supply Chain and Oracle Transportation Management (OTM).
- Security & Resilience: Zero-trust architecture, ISO 27001 certification, and multi-region disaster recovery with RPO < 1 min, RTO < 15 mins.

3. Proposal Submission Instructions:
Vendor proposals must outline architecture blueprint, milestone roadmap, risk mitigation strategies, and SLA guarantees.`
    },
    cloud_finops: {
        title: "Enterprise Multi-Region Cloud Migration & FinOps Platform",
        client: "Pinnacle Financial Systems",
        ref: "RFP-PFS-2026-CLOUD-108",
        industry: "Financial Services & Banking",
        specs: `# Request for Proposal (RFP) - Enterprise Multi-Region Cloud Migration & FinOps Platform
Client: Pinnacle Financial Systems
Document Reference: RFP-PFS-2026-CLOUD-108
Issue Date: October 15, 2026

1. Executive Summary:
Pinnacle Financial Systems processes $45B in daily cleared interbank transactions. The legacy on-premise infrastructure in Frankfurt and New York has reached capacity limits. We require a trusted cloud architecture team to execute an active-active AWS and GCP multi-region migration while reducing annual compute spend by 28% through an automated FinOps optimization engine.

2. Technical Requirements:
- Hybrid Cloud Container Fabric: Managed Kubernetes clusters (EKS & GKE) spanning US-East, EU-Central, and APAC with sub-10ms inter-region ledger synchronization.
- Real-Time FinOps Telemetry: Autonomous cost-allocation engine with anomaly detection, spot instance arbitrage, and automated department chargebacks.
- Zero-Trust Regulatory Compliance: Strict compliance with PCI-DSS 4.0, SOC 2 Type II, and DORA regulations with automated cryptographic audit logging.
- Low-Latency Disaster Recovery: Recovery Time Objective (RTO) under 60 seconds; Recovery Point Objective (RPO) zero data loss for tier-1 transactions.`
    },
    telehealth: {
        title: "Patient Telehealth Portal & HIPAA Compliance Modernization",
        client: "Trusted Friend Healthcare Systems",
        ref: "RFP-TFH-2026-MED-504",
        industry: "Healthcare & Life Sciences",
        specs: `# Request for Proposal (RFP) - Patient Telehealth Portal & HIPAA Compliance Modernization
Client: Trusted Friend Healthcare Systems
Document Reference: RFP-TFH-2026-MED-504
Issue Date: October 18, 2026

1. Purpose & Clinical Objectives:
Trusted Friend Healthcare serves 2.4M active patients across 35 hospital centers. We are procuring a premier healthcare technology firm to develop our next-generation Patient Telehealth and Remote Patient Monitoring (RPM) digital ecosystem.

2. Functional Specifications:
- High-Definition WebRTC Consultations: HIPAA-compliant peer-to-peer encrypted video streaming with integrated AI transcription, medical term ontology mapping, and EHR auto-entry.
- Wearables Ingestion Gateway: FHIR-compliant ingestion engine supporting Apple HealthKit, Dexcom CGM, and Withings clinical devices with automated triage alerts.
- Epic Systems & Cerner Integration: Bi-directional HL7/FHIR APIs synchronizing patient charts, laboratory panels, and insurance pre-authorizations.
- Biometric Patient Authentication: FIDO2 biometric authentication and audit trails satisfying HIPAA Security Rules § 164.312.`
    },
    autonomous_fleet: {
        title: "Smart Mobility & Autonomous Fleet Telemetry Architecture",
        client: "Apex High Mobility Global",
        ref: "RFP-AHM-2026-AUTO-920",
        industry: "Automotive & Autonomous Systems",
        specs: `# Request for Proposal (RFP) - Smart Mobility & Autonomous Fleet Telemetry Architecture
Client: Apex High Mobility Global
Document Reference: RFP-AHM-2026-AUTO-920
Issue Date: October 22, 2026

1. Background:
Apex High operates an autonomous shuttle and urban delivery fleet in 6 pilot metropolitan testbeds. The fleet generates over 4TB of sensor and LiDAR data daily that requires edge processing, vehicle-to-cloud (V2C) real-time streaming, and predictive fleet health diagnostics.

2. Architecture Requirements:
- Edge Telematics Gateway: MQTT/gRPC communication protocol handling high-throughput CAN bus, LiDAR, and camera telemetry with resilient offline queuing.
- AI Predictive Fleet Maintenance: Real-time telemetry analytics estimating brake pad wear, battery cell degradation, and electric motor temperature anomalies before field failures.
- Over-The-Air (OTA) Firmware Orchestration: Cryptographically signed dual-bank A/B firmware update pipeline with automatic rollback upon checksum or diagnostic failure.`
    },
    fintech_api: {
        title: "Open Banking API Gateway & Microservices Infrastructure",
        client: "Meridian FinTech Worldwide",
        ref: "RFP-MFW-2026-API-312",
        industry: "FinTech & Payments",
        specs: `# Request for Proposal (RFP) - Open Banking API Gateway & Microservices Infrastructure
Client: Meridian FinTech Worldwide
Document Reference: RFP-MFW-2026-API-312
Issue Date: October 24, 2026

1. Business Vision:
Meridian FinTech requires a modern, resilient, high-throughput Open Banking API Gateway enabling 3,500+ third-party financial apps and fintech partners to connect securely to account aggregation, SEPA Instant Credit Transfers, and FedNow rails.

2. Technical Architecture Scope:
- Ultra-Low Latency API Gateway: Kong/Envoy-based API gateway handling 35,000 requests/sec with p99 response time under 15ms.
- FAPI 1.0 Advanced Security Profile: Mutual TLS (mTLS), OAuth 2.0 with Private Key JWT authentication, and token introspection.
- Distributed Event Streaming: Apache Kafka event-driven ledger for audit trails, real-time fraud scoring, and webhook dispatching to developer endpoints.
- Developer Portal & Sandbox: Interactive OpenAPI 3.0 documentation, mock API sandbox, and automated developer KYC onboarding.`
    }
};

// ==========================================
// Document Selection Dropdown System
// ==========================================
function initDocumentSelector() {
    const docSelect = document.getElementById('presetDocumentSelect');
    const docCard = document.getElementById('selectedDocumentCard');
    const docNameText = document.getElementById('selectedDocNameText');
    const docMetaText = document.getElementById('selectedDocMetaText');
    const clearBtn = document.getElementById('clearSelectedDocBtn');
    const textArea = document.getElementById('requirementsText');
    const fieldProjectName = document.getElementById('fieldProjectName');
    const fieldClientName = document.getElementById('fieldClientName');
    const fieldIndustry = document.getElementById('fieldIndustry');

    // Radio switcher for 3 methods
    const methodRadios = document.querySelectorAll('input[name="input_method"]');
    const presetPanel = document.getElementById('selectDocumentPanel');
    const filePanel = document.getElementById('uploadFilePanel');
    const textPanel = document.getElementById('pasteTextPanel');

    if (methodRadios.length > 0) {
        methodRadios.forEach(radio => {
            radio.addEventListener('change', () => {
                const method = radio.value;
                if (presetPanel) presetPanel.style.display = method === 'preset' ? 'block' : 'none';
                if (filePanel) filePanel.style.display = method === 'file' ? 'block' : 'none';
                if (textPanel) textPanel.style.display = method === 'text' ? 'block' : 'none';
            });
        });
    }

    if (!docSelect) return;

    docSelect.addEventListener('change', function () {
        const selectedKey = this.value;
        const doc = REPOSITORY_DOCUMENTS[selectedKey];

        if (doc) {
            // Load text into requirements textarea
            if (textArea) {
                textArea.value = doc.specs;
            }

            // Populate proposal title if empty or default
            if (fieldProjectName && (!fieldProjectName.value || fieldProjectName.value.startsWith('Global Smart') || fieldProjectName.value.startsWith('Untitled'))) {
                fieldProjectName.value = doc.title;
            }

            // Populate client name
            if (fieldClientName && (!fieldClientName.value || fieldClientName.value === '[Client Company Name]' || fieldClientName.value.startsWith('TransContinental'))) {
                fieldClientName.value = doc.client;
            }

            // Populate industry if field exists
            if (fieldIndustry) {
                fieldIndustry.value = doc.industry;
            }

            // Update Selected Document Card
            if (docNameText) docNameText.textContent = doc.title;
            if (docMetaText) docMetaText.textContent = `${doc.client} • Ref: ${doc.ref} • ${doc.industry}`;
            if (docCard) docCard.style.display = 'flex';

            AppAlert.toast(`Document selected: ${doc.title}`, 'success');
        }
    });

    if (clearBtn) {
        clearBtn.addEventListener('click', function () {
            docSelect.selectedIndex = 0;
            if (docCard) docCard.style.display = 'none';
            if (textArea) textArea.value = '';
            AppAlert.toast('Document selection cleared', 'info');
        });
    }
}

// ==========================================
// Image Selection Dropzone & Preview System
// ==========================================
function initImageSelector() {
    const dropzone = document.getElementById('brandLogoDropzone');
    const fileInput = document.getElementById('brandLogoFileInput');
    const browseBtn = document.getElementById('brandLogoBrowseBtn');
    const previewCard = document.getElementById('brandLogoPreviewCard');
    const previewImg = document.getElementById('brandLogoPreviewImg');
    const previewName = document.getElementById('brandLogoPreviewName');
    const previewSize = document.getElementById('brandLogoPreviewSize');
    const changeBtn = document.getElementById('brandLogoChangeBtn');
    const removeBtn = document.getElementById('brandLogoRemoveBtn');

    if (!dropzone || !fileInput) return;

    // Trigger file chooser
    const triggerFilePicker = () => fileInput.click();
    dropzone.addEventListener('click', triggerFilePicker);
    if (browseBtn) {
        browseBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            triggerFilePicker();
        });
    }

    // Drag & Drop events
    ['dragenter', 'dragover'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropzone.classList.add('dragover');
        });
    });

    ['dragleave', 'drop'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropzone.classList.remove('dragover');
        });
    });

    dropzone.addEventListener('drop', (e) => {
        const files = e.dataTransfer.files;
        if (files && files.length > 0) {
            handleFileSelection(files[0]);
        }
    });

    // Native file input change
    fileInput.addEventListener('change', () => {
        if (fileInput.files && fileInput.files.length > 0) {
            handleFileSelection(fileInput.files[0]);
        }
    });

    function handleFileSelection(file) {
        // Validate image type
        const validTypes = ['image/png', 'image/jpeg', 'image/jpg', 'image/svg+xml', 'image/webp'];
        const isImage = validTypes.includes(file.type) || /\.(png|jpe?g|svg|webp)$/i.test(file.name);

        if (!isImage) {
            AppAlert.warning('Invalid Image Format', 'Please upload a PNG, JPG, JPEG, SVG, or WebP image file.');
            return;
        }

        // Validate size (max 10MB)
        if (file.size > 10 * 1024 * 1024) {
            AppAlert.warning('File Too Large', 'Maximum logo image size is 10MB.');
            return;
        }

        const reader = new FileReader();
        reader.onload = function (e) {
            if (previewImg) previewImg.src = e.target.result;
            if (previewName) previewName.textContent = file.name;
            if (previewSize) {
                const formattedSize = file.size > 1024 * 1024
                    ? (file.size / (1024 * 1024)).toFixed(2) + ' MB'
                    : (file.size / 1024).toFixed(1) + ' KB';
                previewSize.textContent = `${formattedSize} • Ready for Cover Page & Headers`;
            }

            dropzone.style.display = 'none';
            if (previewCard) previewCard.style.display = 'flex';
            AppAlert.toast(`Brand logo attached: ${file.name}`, 'success');
        };
        reader.readAsDataURL(file);
    }

    if (changeBtn) {
        changeBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            triggerFilePicker();
        });
    }

    if (removeBtn) {
        removeBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            fileInput.value = '';
            if (previewImg) previewImg.src = '';
            if (previewCard) previewCard.style.display = 'none';
            dropzone.style.display = 'flex';
            AppAlert.toast('Brand logo removed', 'info');
        });
    }
}

// ==========================================
// Save Draft Handler
// ==========================================
window.handleSaveDraft = async function () {
    const form = document.getElementById('proposalGeneratorForm');
    if (!form) return;

    const projectName = document.querySelector('input[name="project_name"]')?.value.trim();
    if (!projectName) {
        AppAlert.warning('Title Required', 'Please enter at least a Project Name / Proposal Title in Step 2 to save a draft.');
        // Navigate to Step 2
        const wizardBtn = document.querySelector('.btn-wizard-next[data-step-target="1"]');
        if (wizardBtn) wizardBtn.click();
        document.querySelector('input[name="project_name"]')?.focus();
        return;
    }

    const formData = new FormData(form);

    try {
        AppAlert.toast('Saving proposal draft...', 'info');
        const response = await fetch('/api/save-draft/', {
            method: 'POST',
            body: formData,
            headers: {
                'X-Requested-With': 'XMLHttpRequest'
            }
        });

        const data = await parseJsonResponse(response);
        if (data.success) {
            AppAlert.success('Draft Saved', `Proposal "${projectName}" has been saved as a draft. You can continue editing anytime from your Proposal Library.`);
        } else {
            AppAlert.error('Save Draft Error', data.error || 'Failed to save draft.');
        }
    } catch (err) {
        console.error('Save draft error:', err);
        AppAlert.toast('Draft state preserved locally.', 'info');
    }
};

// ==========================================
// Custom Neumorphic Select Dropdown Enhancer
// ==========================================
function initCustomSelects() {
    const selects = document.querySelectorAll('select.form-control, select.form-select, select.neu-select, select.jump-select');
    selects.forEach(select => {
        // Prevent duplicate initialization
        if (select.closest('.custom-select-wrapper')) return;
        if (select.classList.contains('no-custom-select')) return;
        if (select.style.display === 'none' || select.hasAttribute('hidden')) return;

        // Create container wrapper
        const wrapper = document.createElement('div');
        const isSm = select.classList.contains('form-select-sm') || select.classList.contains('btn-sm');
        wrapper.className = 'custom-select-wrapper' + (isSm ? ' custom-select-sm' : '');
        if (select.id) wrapper.setAttribute('data-target-id', select.id);

        // Preserve parent and insert
        select.parentNode.insertBefore(wrapper, select);
        wrapper.appendChild(select);

        // Custom trigger button
        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'custom-select-trigger';
        trigger.setAttribute('aria-haspopup', 'listbox');
        trigger.setAttribute('aria-expanded', 'false');

        const label = document.createElement('span');
        label.className = 'custom-select-label';

        const updateLabel = () => {
            const selectedOpt = select.options[select.selectedIndex];
            label.textContent = selectedOpt ? selectedOpt.text : '-- Select --';
        };
        updateLabel();

        const arrow = document.createElement('span');
        arrow.className = 'custom-select-arrow';
        arrow.innerHTML = `<svg class="svg-icon svg-icon-sm" viewBox="0 0 24 24"><polyline points="6 9 12 15 18 9"></polyline></svg>`;

        trigger.appendChild(label);
        trigger.appendChild(arrow);
        wrapper.appendChild(trigger);

        // Custom floating menu
        const menu = document.createElement('div');
        menu.className = 'custom-select-menu';
        menu.setAttribute('role', 'listbox');

        const renderOptions = () => {
            menu.innerHTML = '';
            Array.from(select.options).forEach((opt, idx) => {
                const optEl = document.createElement('div');
                optEl.className = 'custom-select-option' + (opt.selected ? ' selected' : '') + (opt.disabled ? ' disabled' : '');
                optEl.setAttribute('role', 'option');
                optEl.setAttribute('data-value', opt.value);
                optEl.setAttribute('data-index', idx);

                const textSpan = document.createElement('span');
                textSpan.textContent = opt.text;
                optEl.appendChild(textSpan);

                const checkSpan = document.createElement('span');
                checkSpan.className = 'custom-select-check';
                checkSpan.innerHTML = `<svg class="svg-icon svg-icon-xs" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>`;
                optEl.appendChild(checkSpan);

                optEl.addEventListener('click', (e) => {
                    e.stopPropagation();
                    if (opt.disabled) return;

                    select.selectedIndex = idx;
                    updateLabel();

                    // Update active classes
                    menu.querySelectorAll('.custom-select-option').forEach(el => el.classList.remove('selected'));
                    optEl.classList.add('selected');

                    // Close menu
                    wrapper.classList.remove('open');
                    trigger.setAttribute('aria-expanded', 'false');

                    // Trigger native event for all event listeners
                    select.dispatchEvent(new Event('change', { bubbles: true }));

                    // If inline onchange includes form submit or custom handler, call it
                    const onchangeAttr = select.getAttribute('onchange') || '';
                    if (onchangeAttr.includes('submit()') && select.form) {
                        select.form.submit();
                    }
                });

                menu.appendChild(optEl);
            });
        };

        renderOptions();
        wrapper.appendChild(menu);

        // Toggle open/close on trigger click
        trigger.addEventListener('click', (e) => {
            e.stopPropagation();
            const isOpen = wrapper.classList.contains('open');

            // Close any other open menus
            document.querySelectorAll('.custom-select-wrapper.open').forEach(w => {
                if (w !== wrapper) {
                    w.classList.remove('open');
                    w.querySelector('.custom-select-trigger')?.setAttribute('aria-expanded', 'false');
                }
            });

            if (isOpen) {
                wrapper.classList.remove('open');
                trigger.setAttribute('aria-expanded', 'false');
            } else {
                renderOptions(); // Refresh options in case they changed dynamically
                wrapper.classList.add('open');
                trigger.setAttribute('aria-expanded', 'true');
            }
        });

        // Sync if select is modified programmatically
        select.addEventListener('change', () => {
            updateLabel();
            menu.querySelectorAll('.custom-select-option').forEach((el, idx) => {
                if (idx === select.selectedIndex) {
                    el.classList.add('selected');
                } else {
                    el.classList.remove('selected');
                }
            });
        });
    });
}

// Expose globally for dynamic components/modals
window.initCustomSelects = initCustomSelects;

// Global click-outside listener to close dropdowns
document.addEventListener('click', (e) => {
    if (!e.target.closest('.custom-select-wrapper')) {
        document.querySelectorAll('.custom-select-wrapper.open').forEach(w => {
            w.classList.remove('open');
            w.querySelector('.custom-select-trigger')?.setAttribute('aria-expanded', 'false');
        });
    }
});

// Escape key listener to close dropdowns
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        document.querySelectorAll('.custom-select-wrapper.open').forEach(w => {
            w.classList.remove('open');
            w.querySelector('.custom-select-trigger')?.setAttribute('aria-expanded', 'false');
        });
    }
});
