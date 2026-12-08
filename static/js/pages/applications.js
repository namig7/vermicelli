(function() {
    let appsData = [];
    let currentPage = 1;
    const appsPager = VM.pager('#paginationControls', {
        id: 'applications',
        onChange: function(page) { currentPage = page; displayApps(page); updatePaginationControls(); }
    });
    let appSortKey = 'id';
    let appSortDirection = 'asc';
    const appSortStorageKey = `vermicelli:${window.currentUsername || 'anonymous'}:applications-sort`;
    const appSortKeys = ['id', 'name', 'release_date'];
    const versioningOptions = {
        semver: {
            label: 'Semantic Versioning (Major.Minor.Patch)',
            defaultValue: '0.0.0',
            pattern: /^\d+\.\d+\.\d+$/,
            hint: 'Use numbers as Major.Minor.Patch, for example 32.12.34.',
            error: 'Initial version must use Major.Minor.Patch, for example 0.0.0.'
        },
        semver_prerelease: {
            label: 'Semantic Versioning (Major.Minor.Patch)',
            defaultValue: '0.0.0',
            pattern: /^\d+\.\d+\.\d+(?:-[A-Za-z][A-Za-z0-9]*)?$/,
            hint: 'Use Major.Minor.Patch or Major.Minor.Patch-id, for example 32.12.34 or 4.1.2-rc1.',
            error: 'Initial version must use Major.Minor.Patch or Major.Minor.Patch-id, for example 0.0.0 or 4.1.2-rc1.'
        },
        semver_build: {
            label: 'Semantic Versioning (Major.Minor.Patch)',
            defaultValue: '0.0.0.0',
            pattern: /^\d+\.\d+\.\d+\.\d+$/,
            hint: 'Use numbers as Major.Minor.Patch.Build, for example 32.12.34.154.',
            error: 'Initial version must use Major.Minor.Patch.Build, for example 0.0.0.0.'
        },
        semver_pre_build: {
            label: 'Semantic Versioning (Major.Minor.Patch)',
            defaultValue: '0.0.0.0',
            pattern: /^\d+\.\d+\.\d+\.\d+(?:-[A-Za-z][A-Za-z0-9]*)?$/,
            hint: 'Use Major.Minor.Patch.Build or Major.Minor.Patch.Build-id, for example 32.12.34.154 or 3.2.1.45-rc1.',
            error: 'Initial version must use Major.Minor.Patch.Build or Major.Minor.Patch.Build-id, for example 0.0.0.0 or 3.2.1.45-rc1.'
        }
    };

    function loadAppSortPreference() {
        try {
            const saved = JSON.parse(localStorage.getItem(appSortStorageKey) || '{}');
            if (appSortKeys.includes(saved.key)) {
                appSortKey = saved.key;
            }
            if (saved.direction === 'asc' || saved.direction === 'desc') {
                appSortDirection = saved.direction;
            }
        } catch (error) {
            localStorage.removeItem(appSortStorageKey);
        }
    }

    function saveAppSortPreference() {
        localStorage.setItem(appSortStorageKey, JSON.stringify({
            key: appSortKey,
            direction: appSortDirection
        }));
    }

    loadAppSortPreference();

    // ================== SweetAlert Helpers ==================
    function getButtonClass(icon, type) {
        // same logic as your snippet
        switch (icon) {
            case 'success':
                return (type === 'confirm'
                    ? 'btn btn-success'
                    : 'btn btn-secondary');
            case 'error':
                return (type === 'confirm'
                    ? 'btn btn-danger'
                    : 'btn btn-secondary');
            case 'warning':
                return (type === 'confirm'
                    ? 'btn btn-primary'
                    : 'btn btn-secondary');
            case 'info':
            default:
                return (type === 'confirm'
                    ? 'btn btn-info'
                    : 'btn btn-secondary');
        }
    }

    function showSwalModal({ title, text, icon, confirmText, cancelText, onConfirm }) {
        Swal.fire({
            title: title || '',
            text: text || '',
            icon: icon || 'info',
            showCancelButton: !!cancelText,
            confirmButtonText: confirmText || 'OK',
            cancelButtonText: cancelText || 'Cancel',
            customClass: {
                popup: 'resource-page-swal bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                confirmButton: getButtonClass(icon, 'confirm'),
                cancelButton: getButtonClass(icon, 'cancel'),
                actions: 'flex justify-center space-x-4'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        }).then((result) => {
            if (result.isConfirmed && typeof onConfirm === 'function') {
                onConfirm();
            }
        });
    }

    // ============== Load & Display Applications ==============
    function loadAppsData(searchQuery = '') {
        $('#appListContainer').html('<div class="vm-loading" role="status" aria-label="Loading"><div class="vm-spinner"></div></div>');
        $.ajax({
            url: '/get_applications_data',
            type: 'GET',
            data: { search: searchQuery },
            success: function(data) {
                appsData = data;
                currentPage = 1;
                displayApps(currentPage);
                updatePaginationControls();
            },
            error: function() {
                $('#appListContainer').html('Error loading applications.');
            }
        });
    }

    // ============== Star and health ==============

    function starButtonHtml(app) {
        const on = !!app.favorite;
        const label = (on ? 'Remove from starred: ' : 'Star ') + (app.name || '');
        return `<button type="button" class="vm-star app-star" data-id="${app.id}" aria-pressed="${on}" aria-label="${$('<div>').text(label).html()}" title="${on ? 'Starred' : 'Star'}">${VM.toggleIconHtml('star', 'star-off')}</button>`;
    }

    function escapeText(value) { return VM.escapeHtml(value); }

    // Deployments left to right in promotion order, as on the Projects matrix.
    const ENV_ORDER = ['development', 'testing', 'staging', 'production'];
    function orderedDeployments(app) {
        return (app.deployments || []).slice().sort(function(a, b) {
            const ia = ENV_ORDER.indexOf(a.type), ib = ENV_ORDER.indexOf(b.type);
            return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib) || String(a.name).localeCompare(String(b.name));
        });
    }

    // Health: one lettered tile per deployment, Dev → Prod (D T S P), green when its health check
    // passes, red when it fails, grey before the first check. A count follows only when one is down.
    const HEALTH_WORD = { up: 'health OK', down: 'health failing', unknown: 'not checked yet' };
    // Health as a pulse: a heartbeat when every checked deployment answers, a broken beat naming
    // what is down, a flat dashed line when nothing has been checked yet.
    const PULSE_ICON = { up: 'activity', down: 'heart-crack', unknown: 'activity' };
    const ENV_SHORT = { development: 'Dev', testing: 'Test', staging: 'Stage', production: 'Prod' };
    function healthHtml(app) {
        const deployments = orderedDeployments(app);
        if (!deployments.length) return '<span class="vm-pulse is-none">No deployments</span>';
        const down = deployments.filter(function(dep) { return dep.health === 'down'; });
        const up = deployments.filter(function(dep) { return dep.health === 'up'; });
        let state;
        let text;
        if (down.length) {
            state = 'down';
            text = down.length === 1 ? `Down: ${ENV_SHORT[down[0].type] || down[0].type_label}` : `${down.length} down`;
        } else if (up.length) {
            state = 'up';
            text = up.length === deployments.length ? 'All up' : `${up.length} of ${deployments.length} up`;
        } else {
            state = 'unknown';
            text = 'Not checked';
        }
        const details = deployments.map(function(dep) { return `${dep.type_label} · ${dep.name}: ${HEALTH_WORD[dep.health]}`; }).join('\n');
        return `<span class="vm-pulse is-${state}" title="${escapeText(details)}">${VM.iconHtml(PULSE_ICON[state])}<span>${escapeText(text)}</span></span>`;
    }

    // Version: the changed part of the number highlighted, as everywhere else.
    function versionHtml(app) {
        if (!app.version_info || app.version_info === 'No versions available') {
            return '<span class="vm-appver is-none">No versions</span>';
        }
        return `<span class="vm-appver">${window.VM.versionChange(app.previous_version, app.version_info, { arrow: false }).outerHTML}</span>`;
    }

    function toggleStar(e) {
        e.preventDefault();
        e.stopPropagation();
        const button = this;
        const id = Number($(button).data('id'));
        const app = appsData.find(function(item) { return item.id === id; });
        if (!app) return;
        const on = !app.favorite;
        button.disabled = true;
        $.ajax({ url: `/api/me/favorites/${id}`, type: on ? 'PUT' : 'DELETE' })
            .done(function() { app.favorite = on; displayApps(currentPage); updatePaginationControls(); })
            .fail(function() { button.disabled = false; VM.toast({ type: 'error', title: 'Could not update the star' }); });
    }

    // ============== Bulk actions ==============
    const selectedApps = new Set();
    let bulkEnabled = false;
    const bulkProjects = (function() {
        try { return JSON.parse(($('#appBulkProjects').text() || '[]')); } catch (error) { return []; }
    })();

    function syncBulkBar() {
        const count = selectedApps.size;
        $('#appBulkBar').prop('hidden', count === 0);
        $('#appBulkCount').text(count === 1 ? '1 application selected' : `${count} applications selected`);
        const boxes = $('.app-select');
        const checked = boxes.filter(':checked').length;
        $('#appSelectAll').prop('checked', boxes.length > 0 && checked === boxes.length).prop('indeterminate', checked > 0 && checked < boxes.length);
    }

    function runBulk(action, extra) {
        const body = Object.assign({ action: action, ids: Array.from(selectedApps) }, extra || {});
        $.ajax({ url: '/api/applications/bulk', type: 'POST', contentType: 'application/json', data: JSON.stringify(body) })
            .done(function(result) {
                const skipped = result.skipped ? ` ${result.skipped} skipped (no permission).` : '';
                VM.toast({ type: 'success', title: result.message, text: `${result.updated} updated.${skipped}` });
                selectedApps.clear();
                syncBulkBar();
                loadAppsData($('#searchForm').find('input[name="search"]').val() || '');
            })
            .fail(function(xhr) {
                VM.toast({ type: 'error', title: 'Bulk action failed', text: (xhr.responseJSON && xhr.responseJSON.error) || 'Please try again.' });
            });
    }

    function bulkLabelDialog(action) {
        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'vm-input';
        input.maxLength = 64;
        input.placeholder = 'e.g. backend';
        input.setAttribute('aria-label', 'Label');
        const known = new Set();
        appsData.forEach(function(app) { String(app.label || '').split(/[,;]/).forEach(function(item) { if (item.trim()) known.add(item.trim()); }); });
        if (known.size) {
            const list = document.createElement('datalist');
            list.id = 'bulkLabelOptions';
            Array.from(known).sort().forEach(function(item) { const option = document.createElement('option'); option.value = item; list.appendChild(option); });
            input.setAttribute('list', 'bulkLabelOptions');
            input.dataset.datalist = '1';
            input._datalist = list;
        }
        const wrap = document.createElement('div');
        wrap.appendChild(input);
        if (input._datalist) wrap.appendChild(input._datalist);
        VM.dialog({
            title: action === 'add_label' ? `Add a label to ${selectedApps.size} applications` : `Remove a label from ${selectedApps.size} applications`,
            content: wrap,
            confirmButtonText: action === 'add_label' ? 'Add label' : 'Remove label',
            showCancelButton: true,
            preConfirm: function() { return input.value.trim() ? input.value.trim() : false; }
        }).then(function(result) {
            if (result.isConfirmed && input.value.trim()) runBulk(action, { label: input.value.trim() });
        });
        setTimeout(function() { input.focus(); }, 50);
    }

    function bulkDeleteDialog() {
        const count = selectedApps.size;
        VM.dialog({
            title: count === 1 ? 'Delete 1 application?' : `Delete ${count} applications?`,
            text: 'Their versions, deployments and history are deleted too. This cannot be undone.',
            icon: 'warning',
            confirmButtonText: 'Delete',
            showCancelButton: true,
            danger: true
        }).then(function(result) {
            if (result.isConfirmed) runBulk('delete');
        });
    }

    function bulkMoveDialog() {
        const select = document.createElement('select');
        select.className = 'vm-input';
        select.setAttribute('aria-label', 'Project');
        const none = document.createElement('option');
        none.value = '';
        none.textContent = 'No project';
        select.appendChild(none);
        bulkProjects.forEach(function(project) {
            const option = document.createElement('option');
            option.value = project.id;
            option.textContent = project.name;
            select.appendChild(option);
        });
        VM.dialog({
            title: `Move ${selectedApps.size} applications`,
            content: select,
            confirmButtonText: 'Move',
            showCancelButton: true
        }).then(function(result) {
            if (result.isConfirmed) runBulk('move_project', { project_id: select.value ? Number(select.value) : null });
        });
    }

    $(document).off('click.vmBulk').on('click.vmBulk', '#appBulkBar [data-bulk]', function() {
        const action = $(this).data('bulk');
        if (action === 'clear') { selectedApps.clear(); $('.app-select').prop('checked', false); $('.app-row').removeClass('is-selected'); syncBulkBar(); return; }
        if (!selectedApps.size) return;
        if (action === 'move_project') bulkMoveDialog();
        else if (action === 'delete') bulkDeleteDialog();
        else bulkLabelDialog(action);
    });

    function displayApps(page) {
        bulkEnabled = appsData.some(function(app) { return app.can_edit; });
        if (!appsData.length) {
            const searching = ($('#searchForm').find('input[name="search"]').val() || '').trim();
            $('#appListContainer').html(searching
                ? `<div class="vm-empty-hint vm-art-bowl my-6"><p class="vm-empty-hint-title">No applications match “${$('<div>').text(searching).html()}”.</p><p class="vm-empty-hint-text">Search looks at names, labels and projects. Clear the search to see every application.</p></div>`
                : `<div class="vm-empty-hint vm-art-plate my-6"><p class="vm-empty-hint-title">No applications yet.</p><p class="vm-empty-hint-text">Create one with <b>New application</b>. Your CI then records each release with one request:</p><pre class="vm-empty-hint-code" data-i18n-skip>curl -X POST "$VERMICELLI_URL/app/&lt;id&gt;/update_version" \
  -H "X-API-Key: $VERMICELLI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"releasenotes": "Fix login redirect", "commit": "'"$GITHUB_SHA"'"}'</pre></div>`);
            return;
        }
        let startIndex = (page - 1) * appsPager.size;
        let endIndex = startIndex + appsPager.size;
        let appsToShow = sortedAppsData().slice(startIndex, endIndex);

        let appListHtml = `
            <div class="responsive-table-wrap bg-white shadow-md rounded-lg border border-gray-200 my-6">
                <table class="responsive-table text-left border-collapse">
                    <thead>
                        <tr>
                            ${bulkEnabled ? `<th class="col-select bg-gray-100 border-b border-gray-200"><input type="checkbox" class="vm-bulk-check" id="appSelectAll" aria-label="Select all applications on this page"></th>` : ''}
                            <th class="col-star bg-gray-100 border-b border-gray-200"><span class="sr-only">Starred</span></th>
                            <th class="col-id w-16 py-4 px-6 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">
                                ${appSortHeader('id', 'ID')}
                            </th>
                            <th class="col-name py-4 px-6 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">
                                ${appSortHeader('name', 'Name')}
                            </th>
                            <th class="hide-sm col-version py-4 px-6 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">
                                Latest version
                            </th>
                            <th class="hide-sm col-health py-4 px-5 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">
                                Health
                            </th>
                            <th class="hide-sm col-date py-4 px-5 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">
                                ${appSortHeader('release_date', 'Release date')}
                            </th>
                            <th class="col-access whitespace-nowrap py-4 px-6 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">
                                Access
                            </th>
                            <th class="col-actions w-32 py-4 px-6 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">
                            </th>
                        </tr>
                    </thead>
                    <tbody>
        `;

        appsToShow.forEach(function(app) {
            let appName = app.name || '';
            let truncatedName = (appName.length > 20)
                ? appName.substring(0, 20) + '…'
                : appName;

            let dateStr = app.change_date || 'N/A';
            let dateTitle = app.change_datetime || dateStr;
            const accessClass = app.access_code === 'RW' ? 'vm-tone vm-tone-write' : 'vm-tone vm-tone-read';
            const deleteButton = app.can_edit ? `
                            <button
                                class="delete-button table-action-button"
                                data-id="${app.id}"
                                aria-label="Delete application"
                            >
                                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="trash" class="w-6 h-6" aria-hidden="true"><path d="M1.69 3.75 L14.81 3.75 M6.25 3.75 L6.25 3.25 A1.36 1.36 0 0 1 7.75 1.75 L8.75 1.75 A1.36 1.36 0 0 1 10.25 3.25 L10.25 3.75"/><path d="M3.28 3.75 L4.06 11.24 C4.37 14.25 4.92 14.75 8.09 14.75 L8.40 14.75 C11.57 14.75 12.12 14.25 12.43 11.24 L13.21 3.75"/><path d="M6.5 6.95 L6.75 11.54 M10 6.95 L9.75 11.54"/></svg>
                            </button>
            ` : '<span class="table-action-button invisible"></span>';

            appListHtml += `
                <tr class="hover:bg-gray-50 cursor-pointer app-row${selectedApps.has(app.id) ? ' is-selected' : ''}" data-id="${app.id}">
                    ${bulkEnabled ? `<td class="col-select border-b border-gray-200">${app.can_edit ? `<input type="checkbox" class="vm-bulk-check app-select" data-id="${app.id}" aria-label="Select ${escapeText(appName)}"${selectedApps.has(app.id) ? ' checked' : ''}>` : ''}</td>` : ''}
                    <td class="col-star border-b border-gray-200">${starButtonHtml(app)}</td>
                    <td class="col-id text-lg text-gray-600 py-4 px-6 border-b border-gray-200">
                        <span class="inline-block bg-gray-200 text-gray-800 rounded-full px-3 py-1 text-sm font-semibold">
                            ${app.id}
                        </span>
                    </td>
                    <td class="col-name text-base text-gray-600 py-4 px-6 border-b border-gray-200">
                        <span class="vm-app-label" data-i18n-skip>
                        ${app.project_name ? `<span class="vm-app-label-project">${escapeText(app.project_name)} /</span>` : ''}
                        <a
                            href="#"
                            class="app-details-link responsive-name-link app-row-name text-gray-800 font-medium hover:text-yellow-700"
                            data-id="${app.id}"
                            title="${escapeText(app.project_name ? app.project_name + ' / ' + appName : appName)}"
                        >
                            ${escapeText(truncatedName)}
                        </a>
                        </span>
                    </td>
                    <td class="hide-sm whitespace-nowrap text-base py-4 px-6 border-b border-gray-200">${versionHtml(app)}</td>
                    <td class="hide-sm whitespace-nowrap text-sm py-4 px-5 border-b border-gray-200">${healthHtml(app)}</td>
                    <td class="date-time-text hide-sm whitespace-nowrap text-sm text-gray-600 py-4 px-5 border-b border-gray-200" title="${dateTitle}">
                        ${dateStr}
                    </td>
                    <td class="col-access whitespace-nowrap text-base text-gray-600 py-4 px-6 border-b border-gray-200">
                        <span class="inline-flex items-center rounded-md border px-2.5 py-1 text-xs font-semibold ${accessClass}">
                            ${window.VMTone ? window.VMTone.label(app.access_code || '') : (app.access_code || '')}
                        </span>
                    </td>
                    <td class="col-actions text-base text-gray-600 py-4 px-6 border-b border-gray-200">
                        <div class="table-actions">
                            <!-- Details Button -->
                            <button
                                class="app-details-link table-action-button"
                                data-id="${app.id}"
                                aria-label="View application details"
                            >
                                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="box" class="size-6" aria-hidden="true"><path d="M9.56 2.26 L12.43 3.96 C13.56 4.63 13.75 4.96 13.75 6.29 L13.75 9.70 C13.75 11.03 13.56 11.36 12.43 12.03 L9.56 13.73 C8.43 14.4 8.04 14.4 6.82 13.73 L3.68 12.03 C2.45 11.36 2.25 11.03 2.25 9.70 L2.25 6.29 C2.25 4.96 2.45 4.63 3.68 3.96 L6.82 2.26 C8.04 1.6 8.43 1.6 9.56 2.26 Z"/><path d="M2.48 4.87 L7.32 7.50 C7.89 7.81 8.57 7.81 9.09 7.50 L13.53 4.87 M8.25 7.73 L8.25 14.29"/></svg>
                            </button>

                            ${deleteButton}
                        </div>
                    </td>
                </tr>
            `;
        });

        appListHtml += `
                    </tbody>
                </table>
            </div>
        `;

        $('#appListContainer').html(appListHtml);

        $('.app-select').on('click', function(e) { e.stopPropagation(); }).on('change', function() {
            const id = Number($(this).data('id'));
            if (this.checked) selectedApps.add(id); else selectedApps.delete(id);
            $(this).closest('tr').toggleClass('is-selected', this.checked);
            syncBulkBar();
        });
        $('#appSelectAll').on('change', function() {
            const on = this.checked;
            $('.app-select').each(function() {
                this.checked = on;
                const id = Number($(this).data('id'));
                if (on) selectedApps.add(id); else selectedApps.delete(id);
                $(this).closest('tr').toggleClass('is-selected', on);
            });
            syncBulkBar();
        });
        // Bound on the button itself: the cells below stop clicks from reaching the row (which opens the app).
        $('#appListContainer .app-star').on('click', toggleStar);
        $('.col-select, .col-star').on('click', function(e) { e.stopPropagation(); });
        syncBulkBar();

        // Re-attach event handlers
        $('.delete-button').off('click').on('click', function(e) {
            e.stopPropagation();
            const appId = $(this).data('id');
            showSwalModal({
                title: 'Are you sure?',
                text: "This will permanently delete the application.",
                icon: 'warning',
                confirmText: 'Yes, delete it!',
                cancelText: 'Cancel',
                onConfirm: function() {
                    deleteApplication(appId);
                }
            });
        });

        $('.app-details-link').off('click').on('click', function(e) {
            e.preventDefault();
            const appId = $(this).data('id');
            window.loadPage('application_details', appId);
        });

        $('#appListContainer .app-row').off('click').on('click', function(e) {
            if ($(e.target).closest('button, a, input, select, textarea, label').length) return;
            window.loadPage('application_details', Number($(this).data('id')));
        });

        $('#appListContainer .app-sort-button').off('click').on('click', function() {
            const nextSortKey = $(this).data('sort-key');
            appSortDirection = appSortKey === nextSortKey && appSortDirection === 'asc'
                ? 'desc'
                : 'asc';
            appSortKey = nextSortKey;
            saveAppSortPreference();
            currentPage = 1;
            displayApps(currentPage);
            updatePaginationControls();
        });
    }

    function appSortHeader(key, label) {
        const active = appSortKey === key;
        return `
            <button type="button" class="table-sort-button app-sort-button" data-sort-key="${key}">
                <span>${label}</span>
                <span class="table-sort-indicator" aria-hidden="true">${sortIndicatorSvg(active ? appSortDirection : 'neutral')}</span>
            </button>
        `;
    }

    function sortIndicatorSvg(direction) {
        if (direction === 'asc') {
            return `
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevron-up" class="table-sort-icon" aria-hidden="true"><path d="M4.25 9.87 L6.82 7.30 C7.47 6.65 8.52 6.65 9.17 7.30 L11.74 9.87"/></svg>
            `;
        }
        if (direction === 'desc') {
            return `
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevron-down" class="table-sort-icon" aria-hidden="true"><path d="M4.25 6.12 L6.82 8.69 C7.47 9.34 8.52 9.34 9.17 8.69 L11.74 6.12"/></svg>
            `;
        }
        return `
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevrons-up-down" class="table-sort-icon" aria-hidden="true"><path d="M5.08 5.71 L6.82 3.97 C7.47 3.32 8.52 3.32 9.17 3.97 L10.91 5.71 M5.08 9.87 L6.82 11.60 C7.47 12.25 8.52 12.25 9.17 11.60 L10.91 9.87"/></svg>
        `;
    }

    function sortedAppsData() {
        const multiplier = appSortDirection === 'asc' ? 1 : -1;
        return appsData.slice().sort(function(left, right) {
            // Starred applications always come first, then the chosen sort.
            if (!!left.favorite !== !!right.favorite) return left.favorite ? -1 : 1;
            let leftValue = '';
            let rightValue = '';

            if (appSortKey === 'id') {
                leftValue = Number(left.id) || 0;
                rightValue = Number(right.id) || 0;
            } else if (appSortKey === 'name') {
                leftValue = (left.name || '').toLowerCase();
                rightValue = (right.name || '').toLowerCase();
            } else if (appSortKey === 'release_date') {
                leftValue = left.change_sort || '';
                rightValue = right.change_sort || '';
            }

            if (leftValue < rightValue) return -1 * multiplier;
            if (leftValue > rightValue) return 1 * multiplier;
            return 0;
        });
    }

    function updatePaginationControls() {
        appsPager.update({ page: currentPage, total: appsData.length });
        currentPage = appsPager.page;
    }


    // DELETE APPLICATION
    function deleteApplication(appId) {
        $.ajax({
            url: `/delete_application/${appId}`,
            type: 'DELETE',
            success: function(response) {
                showSwalModal({
                    title: 'Deleted!',
                    text: response.message,
                    icon: 'success',
                    confirmText: 'OK',
                    onConfirm: function() {
                        loadAppsData();
                    }
                });
            },
            error: function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error deleting application';
                showSwalModal({
                    title: 'Error!',
                    text: `Error: ${error}`,
                    icon: 'error',
                    confirmText: 'OK'
                });
            }
        });
    }

    // =============== Open/Close Modal =================
    window.openModal = function() {
        syncInitialVersionForType(true);
        const dialog = document.getElementById('myModal');
        if (!dialog.open) dialog.showModal();
        loadProjectsSingleSelect();
        setTimeout(function() { $('#name').trigger('focus'); }, 0);
    };
    window.closeModal = function() {
        const dialog = document.getElementById('myModal');
        if (dialog.open) dialog.close();
        $('#createForm')[0].reset();
        syncInitialVersionForType(true);
        $('#selectedProjectId').val('');
        const projectSelect = document.getElementById('selectedProjectId');
        if (projectSelect && projectSelect._vmSearchSelect) projectSelect._vmSearchSelect.refresh();
        resetOwnerSelect('Pick a project first');
    };

    function selectedVersioningType() {
        const prereleaseEnabled = $('#enablePrerelease').is(':checked');
        const buildEnabled = $('#enableBuildNumber').is(':checked');
        if (prereleaseEnabled && buildEnabled) return 'semver_pre_build';
        if (prereleaseEnabled) return 'semver_prerelease';
        if (buildEnabled) return 'semver_build';
        return 'semver';
    }

    function selectedVersioningOption() {
        const selectedType = selectedVersioningType();
        return versioningOptions[selectedType] || versioningOptions.semver;
    }

    function syncInitialVersionForType(forceDefault) {
        $('#versioningType').val(selectedVersioningType());
        const option = selectedVersioningOption();
                $('#prereleaseIdentifierGroup').toggleClass('hidden', !$('#enablePrerelease').is(':checked'));
        if (forceDefault) {
            $('#initialVersion').val(option.defaultValue);
        }
        $('#initialVersionHint').text(option.hint);
    }

    // Clicking the backdrop (the dialog itself, outside its form) closes it.
    $(document).ready(function() {
        $('#myModal').on('click', function(e) {
            if (e.target === this) closeModal();
        }).on('cancel', function(e) {
            e.preventDefault();
            closeModal();
        });
    });

    // ================== FORM SUBMISSION ==================
    $(document).ready(function() {
        // 1) Load data
        const pendingSearchQuery = sessionStorage.getItem('applicationSearchQuery') || '';
        if (pendingSearchQuery) {
            sessionStorage.removeItem('applicationSearchQuery');
            $('#searchForm').find('input[name="search"]').val(pendingSearchQuery);
        }
        loadAppsData(pendingSearchQuery);

        // 2) Search form
        $('#searchForm').on('submit', function(e) {
            e.preventDefault();
            let searchQuery = $(this).find('input[name="search"]').val();
            loadAppsData(searchQuery);
        });

        $('#enablePrerelease, #enableBuildNumber').on('change', function() {
            syncInitialVersionForType(true);
        });

        // 3) Submit create form
        $('#createForm').submit(function(e) {
            e.preventDefault();

            // Extra front-end check if user picked a project
            const projectChoice = $('#selectedProjectId').val().trim();
            if (!projectChoice) {
                // If empty, show error message, do not call the API
                showSwalModal({
                    title: 'Validation error',
                    text: 'Pick a project for the application first.',
                    icon: 'error',
                    confirmText: 'OK'
                });
                return;
            }

            const versioningType = selectedVersioningType();
            $('#versioningType').val(versioningType);
            const versioningOption = selectedVersioningOption();
            const initialVersion = $('#initialVersion').val().trim();
            if (!versioningOption.pattern.test(initialVersion)) {
                showSwalModal({
                    title: 'Validation error',
                    text: versioningOption.error,
                    icon: 'error',
                    confirmText: 'OK'
                });
                return;
            }
            const prereleaseIdentifier = $('#prereleaseIdentifier').val().trim();
            if ($('#enablePrerelease').is(':checked')
                && !prereleaseIdentifier
                && !/-[A-Za-z][A-Za-z0-9]*$/.test(initialVersion)) {
                showSwalModal({
                    title: 'Validation error',
                    text: 'A pre-release label is required when Pre-release label is on.',
                    icon: 'error',
                    confirmText: 'OK'
                });
                return;
            }

            const formData = {
                name: $('#name').val().trim(),
                project_ids: [ projectChoice ], // single pick => array if needed
                link: $('#link').val().trim(),
                label: $('#label').val().trim(),
                owner_user_id: $('#ownerUserId').val() || null,
                oncall_contact: $('#oncallContact').val().trim(),
                versioning_type: versioningType,
                initial_version: initialVersion,
                prerelease_identifier: prereleaseIdentifier
            };

            $.ajax({
                url: '/create_application',
                type: 'POST',
                contentType: 'application/json',
                data: JSON.stringify(formData),
                success: function(response) {
                    if (response.error) {
                        showSwalModal({
                            title: 'Error!',
                            text: response.error,
                            icon: 'error',
                            confirmText: 'OK'
                        });
                    } else {
                        showSwalModal({
                            title: 'Created!',
                            text: response.message,
                            icon: 'success',
                            confirmText: 'OK',
                            onConfirm: function() {
                                closeModal();
                                loadAppsData();
                            }
                        });
                    }
                },
                error: function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error creating application';
                    showSwalModal({
                        title: 'Error!',
                        text: `Error: ${error}`,
                        icon: 'error',
                        confirmText: 'OK'
                    });
                }
            });
        });
    });

    // ========== PROJECT AND OWNER PICKERS ==========
    function resetOwnerSelect(placeholder) {
        $('#ownerUserId').prop('disabled', true).empty()
            .append($('<option value="">').text(placeholder));
    }
    function loadOwnerCandidates(projectId) {
        if (!projectId) { resetOwnerSelect('Pick a project first'); return; }
        resetOwnerSelect('Loading…');
        $.getJSON(`/api/projects/${encodeURIComponent(projectId)}/owner-candidates`).done(function(payload) {
            if ($('#selectedProjectId').val() !== String(projectId)) return;
            const select = $('#ownerUserId').empty().append($('<option value="">').text('No owner yet'));
            (payload.candidates || []).forEach(function(person) {
                const label = person.full_name ? `${person.full_name} (${person.username})` : person.username;
                select.append($('<option>').val(person.id).text(label).attr('data-i18n-skip', ''));
            });
            if (payload.me && (payload.candidates || []).some(function(person) { return person.id === payload.me; })) {
                select.val(String(payload.me));
            }
            select.prop('disabled', false);
        }).fail(function() { resetOwnerSelect('Could not load people'); });
    }
    $(document).on('change', '#selectedProjectId', function() { loadOwnerCandidates(this.value); });

    function loadProjectsSingleSelect() {
        $.ajax({
            url: '/get_projects?access=read_write',
            type: 'GET',
            success: function(allProjects) {
                const select = $('#selectedProjectId').empty()
                    .append($('<option value="">').text(allProjects.length ? 'Select project' : 'No projects yet'));
                $('#projectRequiredNote').toggleClass('hidden', allProjects.length > 0);
                select.prop('disabled', allProjects.length === 0);
                allProjects.forEach(function(proj) {
                    select.append($('<option>').val(proj.id).text(proj.name).attr('data-i18n-skip', ''));
                });
                if (allProjects.length === 1) {
                    select.val(String(allProjects[0].id));
                    loadOwnerCandidates(allProjects[0].id);
                }
                // Many projects: pick with a filterable list instead of a long native menu.
                if (window.VM && VM.searchSelect) {
                    VM.searchSelect(select[0], { placeholder: 'Find a project', empty: 'No projects found.', className: 'vm-ss-block' }).refresh();
                }
            },
            error: function(xhr) {
                console.error('Error loading projects: ' + xhr.responseText);
            }
        });
    }
})();
