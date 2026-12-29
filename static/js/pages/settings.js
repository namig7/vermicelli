/* Account settings page. Server values come from the #settingsData JSON block. */
var settingsTimezoneOptions = JSON.parse(document.getElementById('settingsData').textContent).timezoneOptions || [];

(function() {
    let currentUser = null;
    let activeEditField = null;
    const themeMedia = window.matchMedia('(prefers-color-scheme: dark)');
    const editIcon = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="pencil" class="size-6" aria-hidden="true"><path d="M1.93 12.73 L2.33 10.54 A0.91 0.91 0 0 1 2.58 10.05 L9.06 3.58 A2.18 2.18 0 0 1 12.15 3.58 L12.41 3.84 A2.18 2.18 0 0 1 12.41 6.93 L5.94 13.41 A0.91 0.91 0 0 1 5.46 13.66 L3.26 14.06 A1.14 1.14 0 0 1 1.93 12.73 Z"/><path d="M9.48 5.10 L10.89 6.51"/></svg>`;
    const cancelIcon = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="circle-x" class="w-5 h-5" aria-hidden="true"><path d="M1.6 8 A6.4 6.4 0 1 0 14.4 8 A6.4 6.4 0 1 0 1.6 8 Z"/><path d="M5.79 5.79 L10.20 10.20 M10.20 5.79 L5.79 10.20"/></svg>`;
    let originalProjectData = { name: '', description: '', source_link: '', status: '' };
    let currentEditingProjectId = null;
    let inEditModeLink = false;

    function switchSettingsTab(tabId) {
        $('.settings-tab-panel').addClass('hidden');
        $(`#${tabId}`).removeClass('hidden');

        $('.settings-tab-button').removeClass('active').attr('aria-selected', 'false');
        $(`.settings-tab-button[data-settings-tab="${tabId}"]`).addClass('active').attr('aria-selected', 'true');
    }

    /* Inline "Saved" note next to a group, cleared after a few seconds. */
    const statusTimers = {};
    function showStatus(selector, message, isError) {
        const el = $(selector);
        clearTimeout(statusTimers[selector]);
        el.text(message).toggleClass('is-error', !!isError).toggleClass('is-saved', !isError);
        if (!isError) {
            statusTimers[selector] = setTimeout(function() { el.text('').removeClass('is-saved'); }, 2500);
        }
    }

    function showMessage(selector, message, isError) {
        $(selector)
            .text(message)
            .toggleClass('text-red-600', !!isError)
            .toggleClass('text-green-600', !isError);
    }

    function showSettingsSuccess(message) {
        Swal.fire({
            title: 'Saved',
            text: message,
            icon: 'success',
            confirmButtonText: 'OK',
            customClass: {
                popup: 'bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                confirmButton: 'btn btn-primary',
                actions: 'flex justify-center'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        });
    }

    function requestError(error) {
        return error && error.responseJSON && error.responseJSON.error
            ? error.responseJSON.error
            : 'Request failed.';
    }

    function escapeHtml(value) { return VM.escapeHtml(value); }

    function getStoredThemeSetting() {
        const storedTheme = localStorage.getItem('themePreference');
        return ['light', 'dark', 'system'].includes(storedTheme) ? storedTheme : 'system';
    }

    function getResolvedTheme(themeSetting) {
        if (themeSetting === 'light' || themeSetting === 'dark') {
            return themeSetting;
        }
        return themeMedia.matches ? 'dark' : 'light';
    }

    function applyThemeSetting(themeSetting) {
        const resolvedTheme = getResolvedTheme(themeSetting);
        document.documentElement.dataset.theme = resolvedTheme;
        document.documentElement.style.colorScheme = resolvedTheme;

        $('.settings-theme-button').each(function() {
            const isActive = $(this).data('settings-theme') === themeSetting;
            $(this)
                .toggleClass('bg-yellow-300 text-yellow-900 shadow-sm', isActive)
                .toggleClass('bg-transparent text-gray-600 hover:bg-yellow-100 hover:text-yellow-700', !isActive)
                .attr('aria-pressed', isActive ? 'true' : 'false');
        });


        document.querySelectorAll('.theme-toggle-button').forEach(function(button) {
            const headerTheme = button.dataset.themeValue;
            const isActive = headerTheme === themeSetting || (themeSetting === 'system' && headerTheme === 'system');
            button.classList.toggle('active', isActive);
            button.setAttribute('aria-pressed', isActive ? 'true' : 'false');
        });
    }

    function accessBadge(code, label) {
        const badgeClass = 'vm-tone ' + (window.VMTone ? window.VMTone.forAccess(code) : 'vm-tone-read');
        return `<span class="inline-flex items-center rounded-md border px-2.5 py-1 text-xs font-semibold ${badgeClass}" title="${escapeHtml(label || code || '')}">${escapeHtml((window.VMTone ? window.VMTone.label(code) : code) || 'N/A')}</span>`;
    }

    function roleBadgeClass(role) {
        switch (role) {
            case 'admin':
                return 'vm-tone vm-tone-admin';
            default:
                return 'vm-tone vm-tone-read';
        }
    }

    function statusBadgeClass(isActive) {
        return isActive ? 'vm-tone vm-tone-success' : 'vm-tone vm-tone-none';
    }

    function setSourceLinkDisplay(link) {
        if (!link) {
            $('#modalProjectSourceLinkDisplay').text('');
            return;
        }
        $('#modalProjectSourceLinkDisplay').html(`
            <a href="${link}" target="_blank" class="text-yellow-600 hover:underline hover:text-yellow-700">
                ${link}
            </a>
        `);
    }

    function applyProjectEditState(canEdit) {
        $('#modalProjectDescriptionDisplay').toggleClass('hidden', canEdit);
        $('#modalProjectDescription').toggleClass('hidden', !canEdit).prop('readonly', !canEdit);
        $('#editNameBtn, #editLinkBtn').toggleClass('hidden', !canEdit);
        $('#editProjectStatus-button').toggleClass('hidden', !canEdit);
        $('#editProjectStatus-display').toggleClass('hidden', canEdit);
        if (!canEdit) {
            $('#modalProjectNameInput, #modalProjectSourceLinkInput, #saveChangesBtn').addClass('hidden');
            $('#modalProjectNameDisplay, #modalProjectSourceLinkDisplay').removeClass('hidden');
            $('#editProjectStatus-options').addClass('hidden');
        }
    }

    function checkIfModified() {
        const currentDesc = $('#modalProjectDescription').val().trim();
        const currentLink = $('#modalProjectSourceLinkInput').val().trim();
        const currentStatus = vmSourceText($('#editProjectStatus-selected').text().trim());
        const changed = (
            currentDesc !== originalProjectData.description ||
            currentLink !== originalProjectData.source_link ||
            currentStatus !== originalProjectData.status
        );
        $('#saveChangesBtn').toggleClass('hidden', !changed);
    }

    function initializeCustomSelect(buttonId, optionsId, selectedId) {
        const triggerBtn = document.getElementById(buttonId);
        const optionsList = document.getElementById(optionsId);
        const selectedSpan = document.getElementById(selectedId);
        if (!triggerBtn || !optionsList || !selectedSpan) return;

        const listItems = optionsList.querySelectorAll('li');

        triggerBtn.addEventListener('click', function(e) {
            e.stopPropagation();
            optionsList.classList.toggle('hidden');
            triggerBtn.setAttribute('aria-expanded', optionsList.classList.contains('hidden') ? 'false' : 'true');
        });

        listItems.forEach(function(item) {
            item.addEventListener('click', function() {
                const value = item.dataset.value;
                selectedSpan.textContent = value;
                listItems.forEach(function(other) {
                    const icon = other.querySelector('span svg');
                    if (icon) icon.classList.add('hidden');
                });
                const selectedIcon = item.querySelector('span svg');
                if (selectedIcon) selectedIcon.classList.remove('hidden');
                optionsList.classList.add('hidden');
                triggerBtn.setAttribute('aria-expanded', 'false');
                checkIfModified();
            });
        });

        document.addEventListener('click', function(event) {
            if (!optionsList.contains(event.target) && !triggerBtn.contains(event.target)) {
                optionsList.classList.add('hidden');
                triggerBtn.setAttribute('aria-expanded', 'false');
            }
        });
    }

    function renderAssignments(user) {
        const projectCount = user.assigned_projects ? user.assigned_projects.length : 0;
        const appCount = user.assigned_applications ? user.assigned_applications.length : 0;
        const assignmentsMeta = `${projectCount} project${projectCount === 1 ? '' : 's'} • ${appCount} application${appCount === 1 ? '' : 's'}`;
        $('#settingsAssignmentsMeta').text(assignmentsMeta);

        if (user.platform_role === 'admin' && projectCount === 0) {
            $('#settingsAssignments').html(`
                <div class="settings-admin-summary-tile rounded-lg border px-4 py-4">
                    <p class="text-sm font-medium">Admin accounts have platform-wide access to all projects and applications.</p>
                </div>
            `);
            return;
        }

        if (!projectCount) {
            $('#settingsAssignments').html(`
                <div class="vm-empty is-compact vm-art-plate">
                    <p class="vm-empty-text">No assigned projects yet.</p>
                </div>
            `);
            return;
        }

        $('#settingsAssignments').html(user.assigned_projects.map(function(project) {
            const projectApps = project.applications || [];
            const appsHtml = projectApps.length
                ? projectApps.map(function(app) {
                    return `
                        <div class="flex items-center justify-between gap-3 rounded-md border border-gray-200 bg-white px-3 py-2">
                            <div class="min-w-0">
                                <a href="/application/${app.id}" onclick="window.loadPage('application_details', ${app.id}); return false;" class="vm-strand-link truncate text-sm font-medium text-yellow-600 hover:text-yellow-700">
                                    ${escapeHtml(app.name)}
                                </a>
                                <p class="text-xs text-gray-500">Application access</p>
                            </div>
                            ${accessBadge(app.access_code, app.access_label)}
                        </div>
                    `;
                }).join('')
                : VM.emptyHtml('', 'No applications linked to this project.', { inline: true });

            return `
                <section class="rounded-lg border border-gray-200 bg-gray-50 p-4">
                    <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                        <div>
                            <a href="#" class="vm-strand-link text-base font-semibold text-yellow-600 hover:text-yellow-700" onclick="openProjectDetailsFromSettings(${project.id}); return false;">
                                ${escapeHtml(project.name)}
                            </a>
                            <p class="text-sm text-gray-500">${escapeHtml(project.project_role_label || 'No explicit project role')}</p>
                        </div>
                        ${accessBadge(project.project_role_code || project.access_code, project.project_role_label || project.access_label)}
                    </div>
                    <div class="mt-4 space-y-2">
                        ${appsHtml}
                    </div>
                </section>
            `;
        }).join(''));
    }

    function renderSettings(user) {
        currentUser = user;
        const displayName = user.full_name || user.username;
        showAvatar(user);
        $('#settingsDisplayName').text(displayName);
        $('#settingsUsernameMeta').text(`@${user.username}`);
        $('#settingsUserIdDisplay').text(user.id);
        $('#settingsCreatedAt').addClass('date-time-text').text(user.created_at_display || 'N/A');
        $('#settingsLastSeen').addClass('date-time-text').text(user.last_login_display || 'Never');
        $('#settingsGeneralUsername').text(user.username || 'N/A');
        $('#settingsGeneralEmail').text(user.email || 'Not set');
        $('#settingsGeneralFullName').text(user.full_name || 'Not set');
        $('#settingsProfileJobTitle').text(user.job_title || 'Not set');
        $('#settingsProfileOrganization').text(user.organization || 'Not set');
        $('#settingsProfileDepartment').text(user.department || 'Not set');
        $('#settingsProfileLocation').text(user.location || 'Not set');
        $('#settingsPreferenceTimezone').text(user.timezone || 'UTC');
        $('#settingsDatetimeFormat').val(user.datetime_format || 'iso_24');
        $('#settingsLanguage').val(user.language || '');
        $('#settingsStartPage').val(user.start_page || 'overview');
        $('.settings-density-button').each(function() {
            this.setAttribute('aria-pressed', $(this).data('settings-density') === (user.table_density || 'normal') ? 'true' : 'false');
        });
        document.body.setAttribute('data-density', user.table_density || 'normal');
        $('[data-settings-module]').each(function() {
            this.checked = (user.overview_hidden || []).indexOf(this.getAttribute('data-settings-module')) === -1;
        });
        $('#settingsDatetimeFormatPreview').text(user.datetime_format_label || '2026-04-28 14:30');
        $('#settingsProjectCreation').text(user.platform_role === 'admin' ? 'Allowed' : (user.can_create_projects ? 'Allowed' : 'Not allowed'));
        $('#settingsAccessSummary').text(user.platform_role === 'admin'
            ? 'Platform-wide access'
            : user.can_create_projects
                ? `${(user.assigned_projects || []).length} assigned project${(user.assigned_projects || []).length === 1 ? '' : 's'} • can create projects`
                : `${(user.assigned_projects || []).length} assigned project${(user.assigned_projects || []).length === 1 ? '' : 's'}`);

        $('#settingsRoleBadge')
            .attr('class', `inline-flex items-center rounded-md border px-2.5 py-1 text-xs font-semibold ${roleBadgeClass(user.platform_role)} ${user.platform_role === 'admin' ? 'settings-admin-badge' : ''}`)
            .text(user.platform_role_label || user.platform_role);
        $('#settingsStatusBadge')
            .attr('class', `inline-flex items-center rounded-md border px-2.5 py-1 text-xs font-semibold ${statusBadgeClass(user.is_active)}`)
            .text(user.status || 'Active');

        renderAssignments(user);
        applyThemeSetting(getStoredThemeSetting());
    }

    function buildModalFields(fieldName) {
        if (fieldName === 'email') {
            return {
                title: 'Edit email',
                subtitle: 'Update the email address shown on your account.',
                fields: `
                    <div>
                        <label for="settingsEditEmail" class="block text-sm font-medium text-gray-700">Email</label>
                        <input id="settingsEditEmail" type="email" class="mt-1 block w-full rounded-md border border-gray-300 shadow-sm focus:border-yellow-500 focus:outline-none focus:ring-1 focus:ring-yellow-500" value="${escapeHtml(currentUser.email || '')}">
                    </div>
                `
            };
        }

        if (fieldName === 'full_name') {
            return {
                title: 'Edit full name',
                subtitle: 'Update the display name used across the workspace.',
                fields: `
                    <div>
                        <label for="settingsEditFullName" class="block text-sm font-medium text-gray-700">Full name</label>
                        <input id="settingsEditFullName" type="text" class="mt-1 block w-full rounded-md border border-gray-300 shadow-sm focus:border-yellow-500 focus:outline-none focus:ring-1 focus:ring-yellow-500" value="${escapeHtml(currentUser.full_name || '')}">
                    </div>
                `
            };
        }

        if (fieldName === 'work') {
            const input = function(key, label, placeholder) {
                return `
                    <div>
                        <label for="settingsEdit_${key}" class="block text-sm font-medium text-gray-700">${label} <span class="text-gray-400">(optional)</span></label>
                        <input id="settingsEdit_${key}" type="text" maxlength="120" class="mt-1 block w-full rounded-md border border-gray-300 shadow-sm focus:border-yellow-500 focus:outline-none focus:ring-1 focus:ring-yellow-500" placeholder="${placeholder}" value="${escapeHtml(currentUser[key] || '')}">
                    </div>`;
            };
            return {
                title: 'Edit work details',
                subtitle: 'Shown on your profile so people know who you are. Every field is optional.',
                fields: `<div class="space-y-3">${input('job_title', 'Job title', 'Site reliability engineer')}${input('organization', 'Organization', 'Example Corp')}${input('department', 'Department', 'Platform')}${input('location', 'Location', 'Berlin')}</div>`
            };
        }

        if (fieldName === 'timezone') {
            return {
                title: 'Edit time zone',
                subtitle: 'Choose the time zone used for dates and activity times.',
                fields: `
                    <div>
                        <label for="settingsEditTimezone" class="block text-sm font-medium text-gray-700">Time zone</label>
                        <select id="settingsEditTimezone" class="mt-1 block w-full rounded-md border border-gray-300 shadow-sm focus:border-yellow-500 focus:outline-none focus:ring-1 focus:ring-yellow-500">
                            ${settingsTimezoneOptions.map((name) => `<option value="${name}">${name}</option>`).join('')}
                        </select>
                    </div>
                `
            };
        }

        return {
            title: 'Change password',
            subtitle: 'Enter your current password first, then choose a new one.',
            fields: `
                <div>
                    <label for="settingsEditCurrentPassword" class="block text-sm font-medium text-gray-700">Current password</label>
                    <input id="settingsEditCurrentPassword" type="password" class="mt-1 block w-full rounded-md border border-gray-300 shadow-sm focus:border-yellow-500 focus:outline-none focus:ring-1 focus:ring-yellow-500">
                </div>
                <div>
                    <label for="settingsEditNewPassword" class="block text-sm font-medium text-gray-700">New password</label>
                    <input id="settingsEditNewPassword" type="password" class="mt-1 block w-full rounded-md border border-gray-300 shadow-sm focus:border-yellow-500 focus:outline-none focus:ring-1 focus:ring-yellow-500">
                </div>
                <div>
                    <label for="settingsEditPasswordConfirmation" class="block text-sm font-medium text-gray-700">Confirm new password</label>
                    <input id="settingsEditPasswordConfirmation" type="password" class="mt-1 block w-full rounded-md border border-gray-300 shadow-sm focus:border-yellow-500 focus:outline-none focus:ring-1 focus:ring-yellow-500">
                </div>
            `
        };
    }

    function openEditModal(fieldName) {
        activeEditField = fieldName;
        const modalConfig = buildModalFields(fieldName);
        $('#settingsEditModalTitle').text(modalConfig.title);
        $('#settingsEditModalSubtitle').text(modalConfig.subtitle);
        $('#settingsEditFields').html(modalConfig.fields);
        $('#settingsEditModalMessage').text('').removeClass('text-red-600 text-green-600');
        $('#settingsEditModal').removeClass('hidden');

        if (fieldName === 'timezone') {
            $('#settingsEditTimezone').val(currentUser.timezone || 'UTC');
        }
    }

    function closeEditModal() {
        activeEditField = null;
        $('#settingsEditModal').addClass('hidden');
        $('#settingsEditFields').empty();
        $('#settingsEditModalMessage').text('').removeClass('text-red-600 text-green-600');
    }

    // Avatar: the settings avatar and the header button show the same letters on the same ingredient.
    // Both are picked in a modal opened from the avatar and saved on confirm.
    function paintAvatar(node, text, color) {
        node.textContent = text;
        node.classList.toggle('is-single', text.length === 1);
        node.className = node.className.replace(/\bvm-av-[a-z]+\b/g, '').trim() + ' vm-av-' + color;
    }

    function showAvatar(user) {
        document.querySelectorAll('#settingsAvatar, #userMenuButton').forEach(function (node) {
            paintAvatar(node, user.avatar_text || '?', user.avatar_color);
        });
    }

    function openAvatarModal() {
        const template = document.getElementById('settingsAvatarTemplate');
        if (!template || !currentUser || !window.VM || !VM.dialog) return;
        const root = template.content.firstElementChild.cloneNode(true);
        const chosen = { avatar_color: currentUser.avatar_color, avatar_letter: currentUser.avatar_letter || '' };
        function check(attribute, value) {
            root.querySelectorAll('[' + attribute + ']').forEach(function (node) {
                node.setAttribute('aria-checked', node.getAttribute(attribute) === value ? 'true' : 'false');
            });
        }
        function preview() {
            paintAvatar(root.querySelector('.settings-avatar-preview'), chosen.avatar_letter || currentUser.initials || '?', chosen.avatar_color);
            check('data-avatar-color', chosen.avatar_color);
            check('data-avatar-letter', chosen.avatar_letter);
        }
        preview();
        root.addEventListener('click', function (event) {
            const option = event.target.closest('[data-avatar-color], [data-avatar-letter]');
            if (!option) return;
            if (option.hasAttribute('data-avatar-color')) chosen.avatar_color = option.getAttribute('data-avatar-color');
            else chosen.avatar_letter = option.getAttribute('data-avatar-letter');
            preview();
        });
        VM.dialog({
            title: 'Avatar',
            subtitle: 'Pick a pasta letter and a colour. Everyone sees them.',
            content: root,
            showCancelButton: true,
            confirmButtonText: 'Save'
        }).then(function (result) {
            if (!result.isConfirmed) return;
            $.ajax({ url: '/api/me', method: 'PUT', contentType: 'application/json', data: JSON.stringify(chosen) })
                .done(function (user) {
                    ['avatar_color', 'avatar_letter', 'avatar_text'].forEach(function (key) { currentUser[key] = user[key]; });
                    showAvatar(user);
                    showStatus('#generalSettingsMessage', 'Saved');
                })
                .fail(function (error) { showMessage('#generalSettingsMessage', requestError(error), true); });
        });
    }

    $(document).off('click.avatar').on('click.avatar', '#settingsAvatarButton', openAvatarModal);

    function loadSettings() {
        $.getJSON('/api/me').done(function(user) {
            renderSettings(user);
        }).fail(function(error) {
            showMessage('#generalSettingsMessage', requestError(error), true);
        });
    }

    window.openProjectDetailsFromSettings = function(projectId) {
        $('#modalProjectNameDisplay').removeClass('hidden');
        $('#modalProjectNameInput').addClass('hidden');
        $('#editLinkBtn')
            .html(editIcon)
            .removeClass('hover:text-red-500')
            .addClass('hover:text-blue-500');

        $.getJSON(`/project/${projectId}`).done(function(project) {
            currentEditingProjectId = projectId;
            originalProjectData.name = project.name;
            originalProjectData.description = project.description || '';
            originalProjectData.source_link = project.source_link || '';
            originalProjectData.status = project.status || 'Draft';

            $('#modalProjectNameDisplay').text(originalProjectData.name);
            $('#modalProjectNameInput').val(originalProjectData.name);
            $('#modalProjectDescription').val(originalProjectData.description);
            $('#modalProjectDescriptionDisplay').text(originalProjectData.description || 'No description available.');
            setSourceLinkDisplay(originalProjectData.source_link);
            $('#modalProjectSourceLinkInput').val(originalProjectData.source_link);
            $('#modalProjectCreatedAt').text(project.created_at);
            $('#modalProjectAccessLevel').text(project.project_role_label || project.access_label || 'No Access');
            $('#editProjectStatus-selected').text(originalProjectData.status);
            $('#editProjectStatus-display').text(originalProjectData.status);

            $('#editProjectStatus-options li').each(function() {
                $(this).find('span svg').addClass('hidden');
                if ($(this).data('value') === originalProjectData.status) {
                    $(this).find('span svg').removeClass('hidden');
                }
            });

            $('#modalProjectApplications').empty();
            if (project.applications && project.applications.length > 0) {
                project.applications.forEach(function(app) {
                    $('#modalProjectApplications').append(`
                        <li>
                            <a href="/application/${app.id}" class="text-yellow-500 hover:text-yellow-600" onclick="window.loadPage('application_details', ${app.id}); closeProjectModal(); return false;">
                               ${app.name}
                            </a>
                        </li>
                    `);
                });
            } else {
                $('#modalProjectApplications').append('<li>' + VM.emptyHtml('', 'No applications in this project yet.', { inline: true }) + '</li>');
            }

            inEditModeLink = false;
            $('#saveChangesBtn').addClass('hidden');
            applyProjectEditState(Boolean(project.can_edit));
            $('#projectModal').removeClass('hidden');
        }).fail(function() {
            Swal.fire({
                title: 'Error!',
                text: 'Failed to fetch project details.',
                icon: 'error',
                confirmButtonText: 'OK'
            });
        });
    };

    window.closeProjectModal = function() {
        $('#projectModal').addClass('hidden');
    };

    window.updateProject = function() {
        if (!currentEditingProjectId) return;
        const updatedData = {
            name: vmSourceText($('#modalProjectNameDisplay').text().trim()),
            description: $('#modalProjectDescription').val().trim(),
            source_link: $('#modalProjectSourceLinkInput').val().trim(),
            status: vmSourceText($('#editProjectStatus-selected').text().trim())
        };

        $.ajax({
            url: `/edit_project/${currentEditingProjectId}`,
            type: 'POST',
            contentType: 'application/json',
            data: JSON.stringify(updatedData)
        }).done(function(resp) {
            if (resp.message) {
                Swal.fire({
                    title: 'Success!',
                    text: resp.message,
                    icon: 'success',
                    confirmButtonText: 'OK'
                }).then(function() {
                    openProjectDetailsFromSettings(currentEditingProjectId);
                });
            } else {
                Swal.fire({ title: 'Error!', text: resp.error || 'Unknown error', icon: 'error', confirmButtonText: 'OK' });
            }
        }).fail(function(xhr) {
            const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error updating project';
            Swal.fire({ title: 'Error!', text: error, icon: 'error', confirmButtonText: 'OK' });
        });
    };

    $('#settingsEditForm').on('submit', function(e) {
        e.preventDefault();

        if (activeEditField === 'password') {
            $.ajax({
                url: '/api/me/password',
                method: 'POST',
                contentType: 'application/json',
                data: JSON.stringify({
                    current_password: $('#settingsEditCurrentPassword').val(),
                    new_password: $('#settingsEditNewPassword').val(),
                    password_confirmation: $('#settingsEditPasswordConfirmation').val()
                })
            }).done(function() {
                closeEditModal();
                showSettingsSuccess('Password updated successfully.');
            }).fail(function(error) {
                showMessage('#settingsEditModalMessage', requestError(error), true);
            });
            return;
        }

        const payload = {};
        if (activeEditField === 'email') {
            payload.email = $('#settingsEditEmail').val().trim();
        } else if (activeEditField === 'full_name') {
            payload.full_name = $('#settingsEditFullName').val().trim();
        } else if (activeEditField === 'work') {
            ['job_title', 'organization', 'department', 'location'].forEach(function(key) {
                payload[key] = $('#settingsEdit_' + key).val().trim();
            });
        } else if (activeEditField === 'timezone') {
            payload.timezone = $('#settingsEditTimezone').val().trim();
        }

        $.ajax({
            url: '/api/me',
            method: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify(payload)
        }).done(function(user) {
            const field = activeEditField;
            renderSettings(user);
            closeEditModal();
            showStatus(field === 'timezone' ? '#settingsPreferenceMessage' : '#generalSettingsMessage', 'Saved');
        }).fail(function(error) {
            showMessage('#settingsEditModalMessage', requestError(error), true);
        });
    });

    $('[data-edit-field]').on('click', function() {
        openEditModal($(this).data('edit-field'));
    });

    $('#settingsEditCancel, #settingsEditModalClose').on('click', closeEditModal);

    $('#settingsEditModal').on('click', function(e) {
        if (e.target === this) {
            closeEditModal();
        }
    });

    $('.settings-theme-button').on('click', function() {
        const nextTheme = $(this).data('settings-theme');
        localStorage.setItem('themePreference', nextTheme);
        applyThemeSetting(nextTheme);
        showStatus('#settingsPreferenceMessage', 'Saved');
    });

    $('#settingsDatetimeFormat').on('change', function() {
        const nextFormat = $(this).val();
        $.ajax({
            url: '/api/me',
            method: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify({ datetime_format: nextFormat })
        }).done(function(user) {
            renderSettings(user);
            showStatus('#settingsPreferenceMessage', 'Saved');
        }).fail(function(error) {
            if (currentUser) {
                $('#settingsDatetimeFormat').val(currentUser.datetime_format || 'iso_24');
            }
            showStatus('#settingsPreferenceMessage', requestError(error), true);
        });
    });

    initializeCustomSelect('editProjectStatus-button', 'editProjectStatus-options', 'editProjectStatus-selected');

    $('#editNameBtn').off('click').on('click', function() {
        Swal.fire({
            title: 'Edit project name',
            input: 'text',
            inputLabel: 'Project name',
            inputValue: originalProjectData.name,
            showCancelButton: true,
            confirmButtonText: 'Save',
            cancelButtonText: 'Cancel',
            customClass: {
                popup: 'bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                input: 'border border-gray-300 rounded-md px-3 py-2 focus:shadow-none focus:border-yellow-500 focus:outline-none',
                confirmButton: 'btn btn-primary',
                cancelButton: 'btn btn-secondary',
                actions: 'flex justify-center space-x-4'
            },
            buttonsStyling: false,
            scrollbarPadding: false,
            preConfirm: function(newName) {
                if (!newName) {
                    Swal.showValidationMessage('Project name cannot be empty');
                }
                return newName;
            }
        }).then(function(result) {
            if (!result.isConfirmed) return;
            $.ajax({
                url: `/edit_project/${currentEditingProjectId}`,
                type: 'POST',
                contentType: 'application/json',
                data: JSON.stringify({
                    name: result.value,
                    description: $('#modalProjectDescription').val().trim(),
                    source_link: $('#modalProjectSourceLinkInput').val().trim() || originalProjectData.source_link,
                    status: vmSourceText($('#editProjectStatus-selected').text().trim())
                })
            }).done(function(resp) {
                if (resp.message) {
                    Swal.fire({ title: 'Success!', text: resp.message, icon: 'success', confirmButtonText: 'OK' }).then(function() {
                        openProjectDetailsFromSettings(currentEditingProjectId);
                    });
                } else {
                    Swal.fire({ title: 'Error!', text: resp.error || 'Unknown error', icon: 'error', confirmButtonText: 'OK' });
                }
            }).fail(function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error updating project';
                Swal.fire({ title: 'Error!', text: error, icon: 'error', confirmButtonText: 'OK' });
            });
        });
    });

    $('#editLinkBtn').on('click', function() {
        if (!inEditModeLink) {
            inEditModeLink = true;
            $(this).html(cancelIcon).removeClass('hover:text-blue-500').addClass('hover:text-red-500');
            $('#modalProjectSourceLinkDisplay').addClass('hidden');
            $('#modalProjectSourceLinkInput').removeClass('hidden').focus();
        } else {
            inEditModeLink = false;
            $(this).html(editIcon).removeClass('hover:text-red-500').addClass('hover:text-blue-500');
            setSourceLinkDisplay(originalProjectData.source_link);
            $('#modalProjectSourceLinkInput').val(originalProjectData.source_link).addClass('hidden');
            $('#modalProjectSourceLinkDisplay').removeClass('hidden');
            checkIfModified();
        }
    });

    $('#modalProjectDescription, #modalProjectSourceLinkInput').on('input', function() {
        checkIfModified();
    });

    $('#projectModal').on('click', function(e) {
        if (e.target.id === 'projectModal') {
            closeProjectModal();
        }
    });

    if (themeMedia.addEventListener) {
        themeMedia.addEventListener('change', function() {
            if (getStoredThemeSetting() === 'system') {
                applyThemeSetting('system');
            }
        });
    } else if (themeMedia.addListener) {
        themeMedia.addListener(function() {
            if (getStoredThemeSetting() === 'system') {
                applyThemeSetting('system');
            }
        });
    }

    $('.settings-tab-button').on('click', function() {
        const tabId = $(this).data('settings-tab');
        openSettingsTab(tabId, true);
    });

    function openSettingsTab(tabId, updateHash) {
        if (!document.getElementById(tabId)) tabId = 'profileTab';
        switchSettingsTab(tabId);
        if (tabId === 'securityTab') loadSessions();
        if (tabId === 'assistantsTab') loadKeys();
        if (tabId === 'activityTab') loadActivity();
        if (updateHash && window.history && window.history.replaceState) {
            const hash = tabId === 'profileTab' ? '' : '#' + tabId.replace(/Tab$/, '');
            window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search + hash);
        }
    }


    function savePreference(payload, message, revert) {
        return $.ajax({
            url: '/api/me',
            method: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify(payload)
        }).done(function(user) {
            renderSettings(user);
            showStatus('#settingsPreferenceMessage', message || 'Saved');
        }).fail(function(error) {
            if (revert) revert();
            showStatus('#settingsPreferenceMessage', requestError(error), true);
        });
    }

    $('#settingsLanguage').on('change', function() {
        const language = $(this).val();
        savePreference({ language: language }, null, function() {
            $('#settingsLanguage').val(currentUser ? currentUser.language || '' : '');
        }).done(function() {
            try { document.cookie = 'vm_lang=; Max-Age=0; path=/'; } catch (error) { /* ignore */ }
            window.location.reload();
        });
    });

    $('#settingsStartPage').on('change', function() {
        savePreference({ start_page: $(this).val() }, null, function() {
            $('#settingsStartPage').val(currentUser ? currentUser.start_page : 'overview');
        });
    });

    $('.settings-density-button').on('click', function() {
        savePreference({ table_density: $(this).data('settings-density') }, null);
    });

    $('[data-settings-module]').on('change', function() {
        const hidden = $('[data-settings-module]').filter(function() { return !this.checked; })
            .map(function() { return this.getAttribute('data-settings-module'); }).get();
        savePreference({ overview_hidden: hidden }, null, function() {
            if (currentUser) renderSettings(currentUser);
        });
    });

    /* Active sessions */
    function sessionRow(item) {
        const current = item.current ? ' <span class="vm-badge vm-badge-success">This browser</span>' : '';
        const action = item.current
            ? '<a href="/logout" class="btn btn-secondary">Sign out</a>'
            : `<button type="button" class="btn btn-secondary" data-end-session="${item.id}">Sign out</button>`;
        return `<tr>
            <td data-label="Device"><div class="settings-session-device"><span class="font-medium">${escapeHtml(item.device)}${current}</span><small title="${escapeHtml(item.user_agent)}">${escapeHtml(item.user_agent || '')}</small></div></td>
            <td data-label="IP address" class="font-mono text-sm">${escapeHtml(item.ip_address || '—')}</td>
            <td data-label="Signed in" class="date-time-text">${escapeHtml(item.created_display)}</td>
            <td data-label="Last active">${escapeHtml(item.current ? 'Now' : item.last_seen_display)}</td>
            <td class="text-right">${action}</td>
        </tr>`;
    }

    function loadSessions() {
        $.getJSON('/api/me/sessions').done(function(data) {
            const rows = data.sessions || [];
            $('#settingsSessionsBody').html(rows.length ? rows.map(sessionRow).join('') : '<tr><td colspan="5">' + VM.emptyHtml('', 'No other sessions.', { inline: true }) + '</td></tr>');
            $('#settingsSignOutOthers').prop('disabled', rows.filter(function(row) { return !row.current; }).length === 0);
        }).fail(function(error) {
            showMessage('#settingsSessionsMessage', requestError(error), true);
        });
    }

    $(document).off('click.vmSessions').on('click.vmSessions', '[data-end-session]', function() {
        const id = $(this).data('end-session');
        $.ajax({ url: `/api/me/sessions/${id}`, method: 'DELETE' }).done(function() {
            showMessage('#settingsSessionsMessage', 'Session signed out.', false);
            loadSessions();
        }).fail(function(error) {
            showMessage('#settingsSessionsMessage', requestError(error), true);
        });
    });

    function signOutAll(keepCurrent) {
        Swal.fire({
            title: keepCurrent ? 'Sign out other sessions?' : 'Sign out everywhere?',
            text: keepCurrent
                ? 'Every other browser signed in to your account is signed out. This browser stays signed in.'
                : 'Every browser signed in to your account is signed out, including this one.',
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: keepCurrent ? 'Sign out others' : 'Sign out everywhere',
            cancelButtonText: 'Cancel',
            customClass: { confirmButton: 'btn btn-primary', cancelButton: 'btn btn-secondary', actions: 'flex justify-center space-x-4' },
            buttonsStyling: false
        }).then(function(result) {
            if (!result.isConfirmed) return;
            $.ajax({
                url: '/api/me/sessions/sign-out-all',
                method: 'POST',
                contentType: 'application/json',
                data: JSON.stringify({ keep_current: keepCurrent })
            }).done(function(data) {
                if (data.signed_out_current) {
                    window.location.href = '/login';
                    return;
                }
                showMessage('#settingsSessionsMessage', data.message, false);
                loadSessions();
            }).fail(function(error) {
                showMessage('#settingsSessionsMessage', requestError(error), true);
            });
        });
    }

    $('#settingsSignOutOthers').on('click', function() { signOutAll(true); });
    $('#settingsSignOutAll').on('click', function() { signOutAll(false); });

    /* AI assistants: personal read-only keys */
    function keyRow(item) {
        const until = item.expired ? '<span class="vm-badge vm-badge-danger">Expired</span>' : escapeHtml(item.expires_display);
        const used = item.last_used_display
            ? `<div class="settings-session-device"><span>${escapeHtml(item.last_used_display)}</span><small title="${escapeHtml(item.last_used_by)}">${escapeHtml([item.last_used_ip, item.last_used_by].filter(Boolean).join(' · '))}</small></div>`
            : 'Never';
        return `<tr>
            <td data-label="Name" class="font-medium" data-i18n-skip>${escapeHtml(item.name)}</td>
            <td data-label="Key" class="font-mono text-sm" data-i18n-skip>${escapeHtml(item.mask)}</td>
            <td data-label="Works until">${until}</td>
            <td data-label="Last used">${used}</td>
            <td class="text-right"><button type="button" class="btn btn-secondary" data-delete-key="${item.id}">Delete</button></td>
        </tr>`;
    }

    const assistantCalls = VM.assistantCalls(document.getElementById('settingsCalls'), { url: '/api/me/assistant-calls', id: 'my-assistant-calls' });

    function loadKeys() {
        assistantCalls.load();
        $.getJSON('/api/me/access-keys').done(function(data) {
            const rows = data.keys || [];
            $('#settingsKeysBody').html(rows.map(keyRow).join(''));
            $('#settingsKeysList').prop('hidden', !rows.length);
            $('#settingsKeysOff').prop('hidden', !!data.enabled);
            $('#settingsKeyForm').prop('hidden', !data.enabled);
        }).fail(function(error) {
            showMessage('#settingsKeysMessage', requestError(error), true);
        });
    }

    $('#settingsKeyForm').on('submit', function(event) {
        event.preventDefault();
        const button = $(this).find('button[type="submit"]').prop('disabled', true);
        $.ajax({
            url: '/api/me/access-keys',
            method: 'POST',
            contentType: 'application/json',
            data: JSON.stringify({ name: $('#settingsKeyName').val(), days: Number($('#settingsKeyDays').val()), password: $('#settingsKeyPassword').val() })
        }).done(function(data) {
            showMessage('#settingsKeysMessage', '', false);
            $('#settingsKeyName').val('');
            $('#settingsKeyValue').val(data.key);
            $('#settingsKeyClaude').text(`claude mcp add --scope user --transport http vermicelli ${data.url} --header "Authorization: Bearer ${data.key}"`);
            $('#settingsKeyCodex').text(`export VERMICELLI_KEY="${data.key}"\ncodex mcp add vermicelli --url ${data.url} --bearer-token-env-var VERMICELLI_KEY`);
            $('#settingsKeyNew').prop('hidden', false).trigger('focus');
            loadKeys();
        }).fail(function(error) {
            showMessage('#settingsKeysMessage', requestError(error), true);
        }).always(function() {
            $('#settingsKeyPassword').val('');
            button.prop('disabled', false);
        });
    });

    $('#settingsKeys').on('click', '[data-copy-from]', function() {
        const source = document.getElementById(this.getAttribute('data-copy-from'));
        VM.copy(source.value || source.textContent, 'Text');
    });

    $('#settingsKeys').on('click', '[data-delete-key]', function() {
        const id = $(this).data('delete-key');
        Swal.fire({
            title: 'Delete this key?',
            text: 'The assistant that uses it can no longer read Vermicelli.',
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Delete',
            cancelButtonText: 'Cancel',
            customClass: { confirmButton: 'btn btn-primary', cancelButton: 'btn btn-secondary', actions: 'flex justify-center space-x-4' },
            buttonsStyling: false
        }).then(function(result) {
            if (!result.isConfirmed) return;
            $.ajax({ url: `/api/me/access-keys/${id}`, method: 'DELETE' }).done(function(data) {
                $('#settingsKeyNew').prop('hidden', true);
                showMessage('#settingsKeysMessage', data.message, false);
                loadKeys();
            }).fail(function(error) {
                showMessage('#settingsKeysMessage', requestError(error), true);
            });
        });
    });

    /* My activity */
    let activityKind = 'all';
    const ACTION_TONE = { released: 'vm-badge-success', created: 'vm-badge-success', updated: 'vm-badge-info', deleted: 'vm-badge-danger', restored: 'vm-badge-info' };

    function activityItem(item) {
        const title = item.kind === 'release'
            ? `<button type="button" data-open-app="${item.application_id}">${escapeHtml(item.title)}</button>`
            : escapeHtml(item.title);
        const label = item.kind === 'release' ? 'Released' : (item.action.charAt(0).toUpperCase() + item.action.slice(1));
        const meta = item.kind === 'release'
            ? (item.source ? `Source: ${item.source}` : '') + (item.details ? (item.source ? ' · ' : '') + item.details : '')
            : `${item.entity_type} · ${item.details}`;
        return `<li class="settings-activity-item">
            <span class="vm-badge ${ACTION_TONE[item.action] || 'vm-badge-muted'}">${escapeHtml(label)}</span>
            <div class="min-w-0"><p class="settings-activity-title">${title}</p>${meta ? `<p class="settings-activity-detail">${escapeHtml(meta)}</p>` : ''}</div>
            <time class="settings-activity-when" datetime="${escapeHtml(item.at || '')}" title="${escapeHtml(item.at_display)}">${escapeHtml(item.when)}</time>
        </li>`;
    }

    function loadActivity() {
        $('#settingsActivityList').html('<li class="text-sm text-gray-500">Loading…</li>');
        $.getJSON('/api/me/activity', { kind: activityKind }).done(function(data) {
            const items = data.items || [];
            $('#settingsActivityList').html(items.length ? items.map(activityItem).join('') : '<li class="text-sm text-gray-500">Nothing yet. Releases and changes you make appear here.</li>');
        }).fail(function(error) {
            $('#settingsActivityList').html(`<li class="text-sm text-red-600">${escapeHtml(requestError(error))}</li>`);
        });
    }

    $('.settings-activity-filter').on('click', function() {
        activityKind = $(this).data('activity-kind');
        $('.settings-activity-filter').attr('aria-pressed', 'false');
        $(this).attr('aria-pressed', 'true');
        loadActivity();
    });

    $(document).off('click.vmActivity').on('click.vmActivity', '[data-open-app]', function() {
        const id = $(this).data('open-app');
        if (typeof window.loadPage === 'function') window.loadPage('application_details', id);
        else window.location.href = `/application/${id}/details`;
    });

    loadSettings();
    /* Deep links: /settings#preferences, #security, #assistants, #activity (old #sessions maps to security). */
    (function() {
        const hash = (window.location.hash || '').replace('#', '');
        const aliases = { sessions: 'security', access: 'profile', overview: 'profile' };
        if (hash) openSettingsTab((aliases[hash] || hash) + 'Tab', false);
    })();
})();
