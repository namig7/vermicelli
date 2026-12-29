(function() {
    let logsCurrentPage = 1;
    let logsTotalPages = 1;
    const assistantCalls = VM.assistantCalls(document.getElementById('systemAssistantCalls'), { url: '/api/system/assistant-calls', id: 'assistant-calls', owners: true });
    const logsPager = VM.pager('#logsPaginationControls', {
        id: 'system-logs',
        onChange: function(page) { goToLogsPage(page); }
    });

    function escapeHtml(value) { return VM.escapeHtml(value); }

    // busy adds a strand progress bar under the message while a long action runs.
    function showMessage(selector, message, isError, busy) {
        $(selector)
            .text(message)
            .toggleClass('text-red-600', !!isError)
            .toggleClass('text-green-600', !isError && !busy);
        if (busy) $(selector).append('<span class="vm-strand-progress" role="progressbar" aria-label="In progress"><i></i></span>');
    }

    function setSystemTab(tabId) {
        $('.system-tab-panel').addClass('hidden');
        $('#' + tabId).removeClass('hidden');
        $('#logsToolbarActions').toggleClass('hidden', tabId !== 'logsTab');
        $('.system-tab-button').removeClass('active').attr('aria-selected', 'false');
        $(`.system-tab-button[data-system-tab="${tabId}"]`).addClass('active').attr('aria-selected', 'true');
        if (tabId === 'logsTab') {
            loadSystemLogs();
        }
        if (tabId === 'assistantsTab') {
            assistantCalls.load();
        }
        if (tabId === 'statusesTab') {
            loadStatuses();
        }
        if (tabId === 'mailTab') {
            loadMail();
        }
        if (tabId === 'backupTab') {
            loadBackups();
        }
    }

    function responseFilename(response) {
        const disposition = response.headers.get('Content-Disposition') || '';
        const match = disposition.match(/filename="?([^"]+)"?/);
        return match ? match[1] : 'vermicelli-backup.vmbak';
    }

    function promptPassword(title, text) {
        return Swal.fire({
            title,
            text,
            input: 'password',
            inputAttributes: {
                autocapitalize: 'off',
                autocomplete: 'new-password'
            },
            showCancelButton: true,
            confirmButtonText: 'Continue',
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
            preConfirm: function(password) {
                if (!password) {
                    Swal.showValidationMessage('Password is required.');
                    return false;
                }
                return password;
            }
        }).then(function(result) {
            return result.isConfirmed ? result.value : null;
        });
    }

    function verifyAdminPassword(adminPassword) {
        return fetch('/api/system/verify-admin-password', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ admin_password: adminPassword }),
            credentials: 'same-origin'
        }).then(function(response) {
            return response.json().catch(function() {
                return {};
            }).then(function(payload) {
                if (!response.ok) {
                    throw new Error(payload.error || 'Current admin password is incorrect.');
                }
                return payload;
            });
        });
    }

    function downloadSystemBackup() {
        promptPassword('Encrypt backup', 'Enter the password that will be required to restore this backup.').then(function(backupPassword) {
            if (!backupPassword) return;
            showMessage('#systemBackupMessage', 'Preparing encrypted backup...', false, true);
            fetch('/api/system/backup', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ backup_password: backupPassword }),
                credentials: 'same-origin'
            })
                .then(function(response) {
                    if (!response.ok) {
                        return response.json().catch(function() {
                            return {};
                        }).then(function(payload) {
                            throw new Error(payload.error || 'Backup export failed.');
                        });
                    }
                    const filename = responseFilename(response);
                    return response.blob().then(function(blob) {
                        return { blob, filename };
                    });
                })
                .then(function(result) {
                    const downloadUrl = URL.createObjectURL(result.blob);
                    const link = document.createElement('a');
                    link.href = downloadUrl;
                    link.download = result.filename;
                    document.body.appendChild(link);
                    link.click();
                    link.remove();
                    URL.revokeObjectURL(downloadUrl);
                    showMessage('#systemBackupMessage', 'Encrypted backup exported successfully.', false);
                })
                .catch(function(error) {
                    showMessage('#systemBackupMessage', error.message || 'Backup export failed.', true);
                });
        });
    }

    function importSystemBackup() {
        const fileInput = document.getElementById('backupImportFile');
        const file = fileInput && fileInput.files ? fileInput.files[0] : null;
        if (!file) {
            showMessage('#systemBackupMessage', 'Choose a backup file first.', true);
            return;
        }

        let adminPassword = '';
        promptPassword('Verify admin password', 'Enter your current admin account password.').then(function(password) {
            if (!password) return null;
            adminPassword = password;
            showMessage('#systemBackupMessage', 'Verifying admin password...', false);
            return verifyAdminPassword(adminPassword);
        }).then(function(verified) {
            if (!verified) return null;
            return promptPassword('Decrypt backup', 'Enter the encryption password for this backup file.');
        }).then(function(backupPassword) {
            if (!backupPassword) return;
            Swal.fire({
                title: 'Restore backup?',
                text: 'This will replace all current Vermicelli data and sign you out.',
                icon: 'warning',
                showCancelButton: true,
                confirmButtonText: 'Restore backup',
                cancelButtonText: 'Cancel',
                customClass: {
                    popup: 'bg-white rounded-lg shadow-lg',
                    title: 'text-xl font-bold text-gray-800',
                    content: 'text-gray-700',
                    confirmButton: 'btn btn-danger',
                    cancelButton: 'btn btn-secondary',
                    actions: 'flex justify-center space-x-4'
                },
                buttonsStyling: false,
                scrollbarPadding: false
            }).then(function(result) {
                if (!result.isConfirmed) return;

                const formData = new FormData();
                formData.append('backup', file);
                formData.append('admin_password', adminPassword);
                formData.append('backup_password', backupPassword);
                showMessage('#systemBackupMessage', 'Restoring encrypted backup...', false, true);

                fetch('/api/system/backup/import', {
                    method: 'POST',
                    body: formData,
                    credentials: 'same-origin'
                })
                    .then(function(response) {
                        return response.json().catch(function() {
                            return {};
                        }).then(function(payload) {
                            if (!response.ok) {
                                throw new Error(payload.error || 'Backup restore failed.');
                            }
                            return payload;
                        });
                    })
                    .then(function(payload) {
                        Swal.fire({
                            title: 'Restored',
                            text: payload.message || 'Backup restored successfully. Please sign in again.',
                            icon: 'success',
                            confirmButtonText: 'OK',
                            customClass: {
                                popup: 'bg-white rounded-lg shadow-lg',
                                title: 'text-xl font-bold text-gray-800',
                                content: 'text-gray-700',
                                confirmButton: 'btn btn-success',
                                actions: 'flex justify-center'
                            },
                            buttonsStyling: false,
                            scrollbarPadding: false
                        }).then(function() {
                            window.location.href = '/login';
                        });
                    })
                    .catch(function(error) {
                        showMessage('#systemBackupMessage', error.message || 'Backup restore failed.', true);
                    });
            });
        }).catch(function(error) {
            showMessage('#systemBackupMessage', error.message || 'Backup restore failed.', true);
        });
    }

    function renderSystemLogs(entries) {
        if (!entries.length) {
            $('#systemLogsList').html('<div class="vm-empty is-compact vm-art-plate m-4"><p class="vm-empty-text">No change logs recorded yet.</p></div>');
            return;
        }
        $('#systemLogsList').html(entries.map(function(entry) {
            const name = entry.entity_name ? `<span class="font-semibold text-gray-800">${escapeHtml(entry.entity_name)}</span>` : '<span class="font-semibold text-gray-800">System</span>';
            const entity = entry.entity_type ? `<span class="text-gray-500">${escapeHtml(entry.entity_type)}</span>` : '';
            const details = entry.details ? `<p class="mt-1 text-sm text-gray-500">${escapeHtml(entry.details)}</p>` : '';
            return `
                <article class="log-entry p-4">
                    <time class="date-time-text text-sm font-medium text-gray-500">${escapeHtml(entry.created_at_display || 'N/A')}</time>
                    <div class="min-w-0">
                        <p class="text-sm text-gray-700">${name} ${entity}</p>
                        ${details}
                    </div>
                    <div class="flex flex-col items-start gap-1 sm:items-end">
                        <span class="rounded-md border border-gray-200 bg-white px-2.5 py-1 text-xs font-semibold uppercase text-gray-600">${escapeHtml(entry.action || 'changed')}</span>
                        <span class="text-xs text-gray-500">${escapeHtml(entry.actor_username || 'system')}</span>
                    </div>
                </article>
            `;
        }).join(''));
    }

    function updateLogsPagination(payload) {
        logsCurrentPage = payload.page || 1;
        logsTotalPages = payload.total_pages || 1;
        logsPager.update({ page: logsCurrentPage, total: payload.total_items || 0, size: payload.per_page || logsPager.size });
    }

    function goToLogsPage(page) {
        if (page < 1) return;
        logsCurrentPage = page;
        loadSystemLogs(page);
    }

    function logsSearchQuery() {
        return ($('#logsSearchInput').val() || '').trim();
    }

    function loadSystemLogs(page) {
        const targetPage = page || logsCurrentPage;
        const search = encodeURIComponent(logsSearchQuery());
        showMessage('#systemLogsMessage', 'Loading logs...', false);
        fetch(`/api/system/logs?page=${targetPage}&per_page=${logsPager.size}&search=${search}`, { credentials: 'same-origin' })
            .then(function(response) {
                return response.json().catch(function() {
                    return {};
                }).then(function(payload) {
                    if (!response.ok) {
                        throw new Error(payload.error || 'Could not load logs.');
                    }
                    return payload;
                });
            })
            .then(function(payload) {
                const entries = payload.logs || [];
                renderSystemLogs(entries);
                updateLogsPagination(payload);
                showMessage('#systemLogsMessage', `${payload.total_items || 0} log${payload.total_items === 1 ? '' : 's'}`, false);
            })
            .catch(function(error) {
                $('#systemLogsList').html('<div class="p-5 text-sm text-red-600">Could not load change logs.</div>');
                showMessage('#systemLogsMessage', error.message || 'Could not load logs.', true);
            });
    }

    function renderBaseUrl(payload) {
        $('#baseUrlInput').val(payload.base_url || '');
        $('#effectiveBaseUrl').text(payload.effective_base_url || window.location.origin);
        document.body.dataset.baseUrl = payload.effective_base_url || window.location.origin;
    }

    function loadBaseUrl() {
        fetch('/api/system/settings', { headers: { 'Accept': 'application/json' } })
            .then(function(response) { return response.json(); })
            .then(renderBaseUrl)
            .catch(function() { showMessage('#baseUrlMessage', 'Could not load the current URL.', true); });
    }

    $('#baseUrlForm').on('submit', function(event) {
        event.preventDefault();
        const button = $('#saveBaseUrlButton').prop('disabled', true);
        fetch('/api/system/settings', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
            body: JSON.stringify({ base_url: $('#baseUrlInput').val().trim() })
        })
            .then(function(response) {
                return response.json().then(function(payload) {
                    if (!response.ok) throw new Error(payload.error || payload.message || 'Could not save the URL.');
                    return payload;
                });
            })
            .then(function(payload) {
                renderBaseUrl(payload);
                showMessage('#baseUrlMessage', payload.base_url ? 'Saved. Scripts and links now use this address.' : 'Cleared. Vermicelli uses the address in the browser.', false);
            })
            .catch(function(error) { showMessage('#baseUrlMessage', error.message, true); })
            .finally(function() { button.prop('disabled', false); });
    });

    loadBaseUrl();

    /* Scheduled deployment checks */
    function renderChecks(payload) {
        $('#checkIntervalSelect').val(String(payload.check_interval)).prop('disabled', !payload.can_edit);
        $('#runChecksButton').prop('disabled', !payload.can_edit);
        $('#checksLastRun').text(payload.checks_last_run || 'never');
        if (payload.rollout_window) $('#rolloutWindowSelect').val(String(payload.rollout_window)).prop('disabled', !payload.can_edit);
    }
    $('#rolloutWindowSelect').on('change', function() {
        fetch('/api/system/settings', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
            body: JSON.stringify({ rollout_window: Number(this.value) })
        }).then(function(response) { return response.json().then(function(body) { return { ok: response.ok, body: body }; }); })
            .then(function(result) {
                if (!result.ok) throw new Error(result.body.error || 'Could not save.');
                renderChecks(result.body);
                showMessage('#rolloutMessage', 'Saved', false);
            })
            .catch(function(error) { showMessage('#rolloutMessage', error.message, true); });
    });
    fetch('/api/system/settings', { headers: { 'Accept': 'application/json' } })
        .then(function(response) { return response.json(); })
        .then(renderChecks)
        .catch(function() { /* the URL form already reports load errors */ });
    $('#checkIntervalSelect').on('change', function() {
        fetch('/api/system/settings', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
            body: JSON.stringify({ check_interval: Number(this.value) })
        }).then(function(response) { return response.json().then(function(body) { return { ok: response.ok, body: body }; }); })
            .then(function(result) {
                if (!result.ok) throw new Error(result.body.error || 'Could not save.');
                renderChecks(result.body);
                showMessage('#checksMessage', 'Saved', false);
            })
            .catch(function(error) { showMessage('#checksMessage', error.message, true); });
    });
    $('#runChecksButton').on('click', function() {
        const button = $(this).prop('disabled', true);
        showMessage('#checksMessage', 'Checking…', false);
        fetch('/api/system/checks/run', { method: 'POST', headers: { 'Accept': 'application/json' } })
            .then(function(response) { return response.json().then(function(body) { return { ok: response.ok, body: body }; }); })
            .then(function(result) {
                if (!result.ok) throw new Error(result.body.error || 'Could not run the checks.');
                showMessage('#checksMessage', `Checked ${result.body.checked} deployment${result.body.checked === 1 ? '' : 's'}.`, false);
            })
            .catch(function(error) { showMessage('#checksMessage', error.message, true); })
            .finally(function() { button.prop('disabled', false); });
    });

    /* Git providers and default language */
    function saveSystem(body, messageSelector, okText) {
        return fetch('/api/system/settings', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
            body: JSON.stringify(body)
        }).then(function(response) { return response.json().then(function(payload) { return { ok: response.ok, body: payload }; }); })
            .then(function(result) {
                if (!result.ok) throw new Error(result.body.error || 'Could not save.');
                showMessage(messageSelector, okText, false);
                return result.body;
            })
            .catch(function(error) { showMessage(messageSelector, error.message, true); });
    }
    function renderProviders(payload) {
        const list = $('#gitProvidersList').empty();
        (payload.git_provider_choices || []).forEach(function(choice) {
            const label = $('<label class="vm-provider"><input type="checkbox"><span data-i18n-skip></span></label>');
            label.find('input').val(choice.code).prop('checked', payload.git_providers.indexOf(choice.code) !== -1).prop('disabled', !payload.can_edit);
            label.find('span').text(choice.label);
            list.append(label);
        });
        const select = $('#defaultLanguageSelect').empty().prop('disabled', !payload.can_edit);
        (payload.languages || []).forEach(function(language) {
            select.append($('<option>').val(language.code).text(language.label));
        });
        select.val(payload.default_language);
        $('#signupToggle').prop('checked', !!payload.self_signup).prop('disabled', !payload.can_edit);
        $('#assistantsToggle').prop('checked', !!payload.assistant_access).prop('disabled', !payload.can_edit);
    }
    $('#assistantsToggle').on('change', function() {
        const on = this.checked;
        saveSystem({ assistant_access: on }, '#assistantsMessage', on ? 'Saved. Personal keys work.' : 'Saved. No assistant can read Vermicelli now.');
    });
    $('#signupToggle').on('change', function() {
        const on = this.checked;
        saveSystem({ self_signup: on }, '#signupMessage', on ? 'Saved. The sign-in page links to sign-up.' : 'Saved. Only admins can create accounts now.');
    });
    fetch('/api/system/settings', { headers: { 'Accept': 'application/json' } })
        .then(function(response) { return response.json(); })
        .then(renderProviders)
        .catch(function() { /* the URL form already reports load errors */ });
    $('#gitProvidersList').on('change', 'input', function() {
        const chosen = $('#gitProvidersList input:checked').map(function() { return this.value; }).get();
        saveSystem({ git_providers: chosen }, '#gitProvidersMessage', chosen.length ? 'Saved' : 'Saved. Only the generic script and curl snippets are offered.')
            .then(function(body) { if (body) document.body.dataset.gitProviders = body.git_providers.join(','); });
    });
    $('#defaultLanguageSelect').on('change', function() {
        saveSystem({ default_language: this.value }, '#defaultLanguageMessage', 'Saved');
    });

    /* Email */
    const mailForm = document.getElementById('mailForm');
    const mailField = function(name) { return mailForm.elements.namedItem(name); };
    let mailState = null;
    function mailRequest(url, method, body) {
        return fetch(url, {
            method: method,
            headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
            body: body ? JSON.stringify(body) : undefined,
            credentials: 'same-origin'
        }).then(function(response) {
            return response.json().catch(function() { return {}; }).then(function(payload) {
                if (!response.ok) throw new Error(payload.error || 'Could not save.');
                return payload;
            });
        });
    }
    function mailValues() {
        const values = {};
        ['host', 'port', 'security', 'username', 'password', 'from_address', 'from_name'].forEach(function(name) {
            values[name] = name === 'password' ? mailField(name).value : mailField(name).value.trim();
        });
        return values;
    }
    function mailNotice(kind, text, action) {
        const notice = $('<div class="vm-banner" role="note"><span></span></div>').addClass('vm-banner-' + kind);
        notice.find('span').text(text);
        if (action) notice.append(action);
        $('#mailNotices').append(notice);
    }
    // fillForm is false after switching email off or changing another switch, so typed values stay.
    function renderMail(state, fillForm) {
        mailState = state;
        $('#mailToggle').prop('checked', state.enabled);
        $('#mailFields, #mailOutagesForm, #mailAttentionForm').toggleClass('hidden', !state.enabled);
        $('#mailOutagesToggle').prop('checked', state.outages);
        $('#mailAttentionToggle').prop('checked', state.attention);
        $('#mailLastSent').toggleClass('hidden', !(state.enabled && state.last_sent)).find('span').text(state.last_sent || '');
        if (fillForm) {
            ['host', 'port', 'security', 'username', 'from_address'].forEach(function(name) { mailField(name).value = state[name]; });
            mailField('from_name').value = state.from_name || 'Vermicelli';
            mailField('password').value = '';
            if (!$('#mailTestTo').val()) $('#mailTestTo').val(state.test_to);
        }
        mailField('password').placeholder = state.has_password ? '••••••••' : '';
        $('#mailPasswordHint').text(state.has_password ? 'Saved. Leave empty to keep it.' : 'Stored encrypted.');
        $('#mailNotices').empty();
        if (!state.enabled) return;
        if (state.password_unreadable) mailNotice('danger', 'The saved password cannot be read because SECRET_KEY has changed. Enter it again.');
        if (state.last_error) mailNotice('danger', state.last_error.at + ' · ' + state.last_error.text);
        if (!state.base_url_set) {
            const open = $('<button type="button" class="vm-btn vm-btn-secondary vm-btn-sm">Set the URL</button>').on('click', function() {
                setSystemTab('generalTab');
                $('#baseUrlInput').trigger('focus');
            });
            mailNotice('warning', 'Password reset and invitations are off until the Vermicelli URL is set: the links in the messages need it.', open);
        }
        if (state.shared_addresses) {
            const count = state.shared_addresses;
            mailNotice('warning', count === 1 ? '1 email address is used by several accounts. They can sign in only by username.' : `${count} email addresses are used by several accounts. They can sign in only by username.`);
        }
        if (state.users_without_email) {
            const count = state.users_without_email;
            mailNotice('info', count === 1 ? '1 active account has no email address and cannot reset its password.' : `${count} active accounts have no email address and cannot reset their passwords.`);
        }
    }
    function loadMail() {
        mailRequest('/api/system/mail', 'GET').then(function(state) { renderMail(state, true); })
            .catch(function(error) { showMessage('#mailMessage', error.message, true); });
    }
    function saveMail() {
        const button = $('#saveMailButton').prop('disabled', true);
        return mailRequest('/api/system/mail', 'PUT', Object.assign(mailValues(), { enabled: true }))
            .then(function(state) {
                renderMail(state, true);
                showMessage('#mailMessage', 'Saved. Send a test message to check it.', false);
            })
            .catch(function(error) { showMessage('#mailMessage', error.message, true); })
            .finally(function() { button.prop('disabled', false); });
    }
    $('#mailForm').on('submit', function(event) {
        event.preventDefault();
        saveMail();
    });
    // Off is saved at once. On is saved with the server, which may already be known from before.
    $('#mailToggle').on('change', function() {
        showMessage('#mailMessage', '', false);
        if (this.checked) {
            $('#mailFields').removeClass('hidden');
            if (mailState && mailState.host && mailState.from_address) saveMail();
            else mailField('host').focus();
            return;
        }
        if (!mailState || !mailState.enabled) {
            $('#mailFields').addClass('hidden');
            return;
        }
        mailRequest('/api/system/mail', 'PUT', { enabled: false })
            .then(function(state) {
                renderMail(state, false);
                showMessage('#mailMessage', 'Saved. Vermicelli sends no email now.', false);
            })
            .catch(function(error) {
                $('#mailToggle').prop('checked', true);
                showMessage('#mailMessage', error.message, true);
            });
    });
    $(mailField('security')).on('change', function() {
        mailField('port').value = this.options[this.selectedIndex].dataset.port;
    });
    $('#testMailButton').on('click', function() {
        const button = $(this).prop('disabled', true);
        showMessage('#mailMessage', 'Sending the test message...', false, true);
        mailRequest('/api/system/mail/test', 'POST', Object.assign(mailValues(), { to: $('#mailTestTo').val().trim() }))
            .then(function(payload) { showMessage('#mailMessage', payload.message, false); })
            .catch(function(error) { showMessage('#mailMessage', error.message, true); })
            .finally(function() { button.prop('disabled', false); });
    });
    $('#mailTestTo').on('keydown', function(event) {
        if (event.key !== 'Enter') return;
        event.preventDefault();
        $('#testMailButton').trigger('click');
    });
    $('#mailAttentionToggle').on('change', function() {
        const on = this.checked;
        mailRequest('/api/system/mail', 'PUT', { attention: on })
            .then(function(state) {
                renderMail(state, false);
                showMessage('#mailAttentionMessage', 'Saved', false);
            })
            .catch(function(error) {
                $('#mailAttentionToggle').prop('checked', !on);
                showMessage('#mailAttentionMessage', error.message, true);
            });
    });
    $('#mailOutagesToggle').on('change', function() {
        const on = this.checked;
        mailRequest('/api/system/mail', 'PUT', { outages: on })
            .then(function(state) {
                renderMail(state, false);
                showMessage('#mailOutagesMessage', 'Saved', false);
            })
            .catch(function(error) {
                $('#mailOutagesToggle').prop('checked', !on);
                showMessage('#mailOutagesMessage', error.message, true);
            });
    });

    /* Project status sets */
    // Ingredient colours: olive, porcini, egg, saffron, basil, spinach, paprika, tomato, beet, squid ink.
    const STATUS_PALETTE = ['#8a876b', '#8b6c52', '#d89528', '#f5a23d', '#78a85f', '#4f8a4b', '#dd7a45', '#c8553d', '#9a4560', '#3d4550'];
    const ICON_X = VM.iconHtml('x', 'vm-icon');
    let statusesEditable = false;
    function statusRow(item, isDefault) {
        const used = item.projects || 0;
        const row = $(`
            <li class="vm-status-row">
                <input type="color" class="vm-status-color" aria-label="Colour">
                <input type="text" class="vm-status-name" maxlength="50" aria-label="Status name" placeholder="Status name">
                <span class="vm-status-preview"></span>
                <span class="vm-status-usage"></span>
                <span class="vm-status-move">
                    <button type="button" class="vm-status-btn" data-move="-1" aria-label="Move up">↑</button>
                    <button type="button" class="vm-status-btn" data-move="1" aria-label="Move down">↓</button>
                    <button type="button" class="vm-status-btn vm-status-remove" aria-label="Remove status">×</button>
                </span>
            </li>`);
        row.find('.vm-status-color').val(item.color || STATUS_PALETTE[0]);
        row.find('.vm-status-name').val(item.name || '');
        row.data('previous', item.name || '');
        row.data('projects', used);
        row.find('.vm-status-usage').text(used ? `${used} project${used === 1 ? '' : 's'}` : 'Not used');
        const remove = row.find('.vm-status-remove');
        if (isDefault) {
            row.addClass('is-default');
            row.find('.vm-status-name').prop('readonly', true).attr('title', 'Default status: the name stays');
            remove.css('visibility', 'hidden').attr('aria-hidden', 'true');
        } else if (used) {
            remove.attr('title', 'In use: move its projects to another status first');
        }
        updateStatusPreview(row);
        return row;
    }
    function updateStatusPreview(row) {
        const name = row.find('.vm-status-name').val().trim() || 'Preview';
        const color = row.find('.vm-status-color').val();
        row.find('.vm-status-preview').html(`<span class="vm-status" style="--status-color: ${escapeHtml(color)}"><i class="vm-status-dot" aria-hidden="true"></i>${escapeHtml(name)}</span>`);
    }
    function statusSetBlock(set) {
        const isDefault = !!set.default;
        const used = set.projects || 0;
        const block = $(`
            <section class="vm-status-set">
                <div class="vm-status-set-head">
                    <input type="text" class="vm-input vm-status-set-name" maxlength="40" aria-label="Set name" placeholder="Set name">
                    <span class="vm-badge vm-status-set-kind"></span>
                    <span class="vm-status-usage vm-status-set-usage"></span>
                    <button type="button" class="vm-icon-btn vm-icon-btn-danger vm-status-set-remove" aria-label="Remove set" title="Remove set">${ICON_X}</button>
                </div>
                <ol class="vm-statuses-list" aria-label="Statuses"></ol>
                <button type="button" class="vm-btn vm-btn-ghost vm-btn-sm vm-status-add">+ Add status</button>
            </section>`);
        block.data('key', set.key || '');
        block.data('projects', used);
        block.toggleClass('is-default', isDefault);
        block.find('.vm-status-set-name').val(set.name || '').prop('readonly', isDefault);
        block.find('.vm-status-set-kind').text(isDefault ? 'Default' : 'Your own').toggleClass('vm-badge-brand', !isDefault);
        block.find('.vm-status-set-usage').text(used ? `${used} project${used === 1 ? '' : 's'}` : 'Not used');
        if (isDefault) {
            block.find('.vm-status-set-remove, .vm-status-add').remove();
        } else if (used) {
            block.find('.vm-status-set-remove').attr('title', 'In use: move its projects to another set first');
        }
        const list = block.find('ol');
        (set.statuses || []).forEach(function(item) { list.append(statusRow(item, isDefault)); });
        return block;
    }
    function applyStatusLocks() {
        $('#statusesForm :input').prop('disabled', !statusesEditable);
        if (!statusesEditable) return;
        $('#statusSets .vm-status-remove').each(function() {
            const li = $(this).closest('li');
            $(this).prop('disabled', !!li.data('projects') || li.hasClass('is-default') || li.siblings().length === 0);
        });
        $('#statusSets .vm-status-set-remove').each(function() {
            $(this).prop('disabled', !!$(this).closest('.vm-status-set').data('projects'));
        });
    }
    function renderStatuses(payload) {
        statusesEditable = !!payload.can_edit;
        const holder = $('#statusSets').empty();
        (payload.sets || []).forEach(function(set) { holder.append(statusSetBlock(set)); });
        applyStatusLocks();
    }
    function loadStatuses() {
        $.getJSON('/api/system/project-statuses').done(renderStatuses)
            .fail(function() { showMessage('#statusesMessage', 'Could not load the statuses.', true); });
    }
    $('#statusSets').on('input', '.vm-status-name, .vm-status-color', function() {
        updateStatusPreview($(this).closest('li'));
    });
    $('#statusSets').on('click', '[data-move]', function() {
        const row = $(this).closest('li');
        if (Number($(this).data('move')) < 0) row.prev().before(row); else row.next().after(row);
    });
    $('#statusSets').on('click', '.vm-status-remove', function() {
        $(this).closest('li').remove();
        applyStatusLocks();
    });
    $('#statusSets').on('click', '.vm-status-add', function() {
        const list = $(this).closest('.vm-status-set').find('ol');
        const row = statusRow({ name: '', color: STATUS_PALETTE[list.children().length % STATUS_PALETTE.length], projects: 0 }, false);
        list.append(row);
        applyStatusLocks();
        row.find('.vm-status-name').trigger('focus');
    });
    $('#statusSets').on('click', '.vm-status-set-remove', function() {
        $(this).closest('.vm-status-set').remove();
    });
    $('#addStatusSetButton').on('click', function() {
        const block = statusSetBlock({ key: '', name: '', default: false, projects: 0, statuses: [
            { name: '', color: STATUS_PALETTE[1], projects: 0 }
        ] });
        $('#statusSets').append(block);
        applyStatusLocks();
        block.find('.vm-status-set-name').trigger('focus');
    });
    $('#statusesForm').on('submit', function(event) {
        event.preventDefault();
        const sets = $('#statusSets .vm-status-set').map(function() {
            const block = $(this);
            return {
                key: block.data('key') || '',
                name: block.find('.vm-status-set-name').val().trim(),
                statuses: block.find('li').map(function() {
                    const row = $(this);
                    return { name: row.find('.vm-status-name').val().trim(), color: row.find('.vm-status-color').val(), previous: row.data('previous') || '' };
                }).get()
            };
        }).get();
        const button = $('#saveStatusesButton').prop('disabled', true);
        $.ajax({ url: '/api/system/project-statuses', method: 'PUT', contentType: 'application/json', data: JSON.stringify({ sets: sets }) })
            .done(function(payload) { renderStatuses(payload); showMessage('#statusesMessage', 'Saved', false); })
            .fail(function(xhr) { showMessage('#statusesMessage', (xhr.responseJSON && xhr.responseJSON.error) || 'Could not save.', true); })
            .always(function() { button.prop('disabled', false); });
    });

    $('.system-tab-button').on('click', function() {
        setSystemTab($(this).data('system-tab'));
    });
    $('#logsSearchForm').on('submit', function(event) {
        event.preventDefault();
        logsCurrentPage = 1;
        loadSystemLogs(1);
    });
    $('#logsSearchInput').on('input', function() {
        logsCurrentPage = 1;
        loadSystemLogs(1);
    });
    /* Scheduled backups */
    const backupForm = document.getElementById('backupScheduleForm');
    const backupField = function(name) { return backupForm.elements.namedItem(name); };
    function fileSize(bytes) {
        return bytes < 1024 * 1024 ? Math.max(1, Math.round(bytes / 1024)) + ' KB' : (bytes / 1024 / 1024).toFixed(1) + ' MB';
    }
    function renderBackups(state) {
        const keep = $(backupField('keep')).empty();
        state.keep_choices.forEach(function(count) { keep.append($('<option>').val(count).text(count)); });
        keep.val(String(state.keep));
        backupField('schedule').value = state.schedule;
        backupField('password').value = '';
        backupField('password').placeholder = state.has_password ? '••••••••' : '';
        $('#backupPasswordHint').text(state.has_password ? 'Saved. Leave empty to keep it. A new password applies to new backups only.' : 'At least 8 characters. You need it to restore, so keep it outside this server.');
        $('#makeBackupButton').toggleClass('hidden', !state.has_password);
        $('#backupLastOk').text(state.last_ok || 'never').attr('data-i18n-skip', state.last_ok ? '' : null);
        $('#backupFolder').text(state.folder);
        $('#backupNotices').empty();
        if (state.problem) $('#backupNotices').append($('<div class="vm-banner vm-banner-danger" role="alert"><span></span></div>').find('span').text(state.problem).end());
        const list = $('#backupFiles').empty();
        state.files.forEach(function(file) {
            const row = $('<li><span class="vm-backup-made" data-i18n-skip></span><span class="vm-backup-size" data-i18n-skip></span><a class="vm-btn vm-btn-ghost vm-btn-sm" download>Download</a></li>');
            row.find('.vm-backup-made').text(file.made).attr('title', file.name);
            row.find('.vm-backup-size').text(fileSize(file.size));
            row.find('a').attr('href', '/api/system/backups/' + encodeURIComponent(file.name));
            list.append(row);
        });
    }
    function loadBackups() {
        mailRequest('/api/system/backup-schedule', 'GET').then(renderBackups)
            .catch(function(error) { showMessage('#backupScheduleMessage', error.message, true); });
    }
    function changeBackups(button, busyText, url, method, body, doneText) {
        $(button).prop('disabled', true);
        showMessage('#backupScheduleMessage', busyText, false, true);
        mailRequest(url, method, body)
            .then(function(state) {
                renderBackups(state);
                showMessage('#backupScheduleMessage', state.problem ? '' : doneText, false);
            })
            .catch(function(error) { showMessage('#backupScheduleMessage', error.message, true); })
            .finally(function() { $(button).prop('disabled', false); });
    }
    $('#backupScheduleForm').on('submit', function(event) {
        event.preventDefault();
        const off = backupField('schedule').value === 'off';
        changeBackups('#saveBackupScheduleButton', 'Saving...', '/api/system/backup-schedule', 'PUT',
            { schedule: backupField('schedule').value, keep: Number(backupField('keep').value), password: backupField('password').value },
            off ? 'Saved. Backups are made only by hand now.' : 'Saved');
    });
    $('#makeBackupButton').on('click', function() {
        changeBackups(this, 'Making a backup...', '/api/system/backups', 'POST', null, 'The backup is ready and was checked.');
    });

    $('#exportBackupButton').on('click', downloadSystemBackup);
    $('#importBackupButton').on('click', importSystemBackup);
    const linkedTab = { '#backups': 'backupTab', '#assistants': 'assistantsTab' }[window.location.hash];
    if (linkedTab) setSystemTab(linkedTab);
})();
