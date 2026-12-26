(function() {
    const panels = {
        languageStep: document.getElementById('languageStep'),
        welcomeStep: document.getElementById('welcomeStep'),
        databaseChoiceStep: document.getElementById('databaseChoiceStep'),
        databaseConfigStep: document.getElementById('databaseConfigStep'),
        gitProvidersStep: document.getElementById('gitProvidersStep'),
        mailStep: document.getElementById('mailStep'),
        adminSetupStep: document.getElementById('adminSetupStep'),
        restoreBackupStep: document.getElementById('restoreBackupStep'),
        restoreTargetStep: document.getElementById('restoreTargetStep'),
        restoreConfirmStep: document.getElementById('restoreConfirmStep'),
        finishStep: document.getElementById('finishStep')
    };
    const initialSetupForm = document.getElementById('initialSetupForm');
    const postgresSetupForm = document.getElementById('postgresSetupForm');
    const databaseHiddenFields = document.getElementById('databaseHiddenFields');
    const adminBackButton = document.getElementById('adminBackButton');
    const initialSetupMessage = document.getElementById('initialSetupMessage');
    const databaseChoiceButtons = document.querySelectorAll('[data-database-choice]');
    const continueDatabaseChoice = document.getElementById('continueDatabaseChoice');
    const databaseConfigTitle = document.getElementById('databaseConfigTitle');
    const databaseConfigDescription = document.getElementById('databaseConfigDescription');
    const continueDatabaseConfig = document.getElementById('continueDatabaseConfig');
    const databaseConfigMessage = document.getElementById('databaseConfigMessage');
    const testPostgresButton = document.getElementById('testPostgresConnection');
    const databaseTestMessage = document.getElementById('databaseTestMessage');
    const fileInput = document.getElementById('bootstrapBackupFile');
    const passwordInput = document.getElementById('bootstrapBackupPassword');
    const verifyBackupButton = document.getElementById('verifyBackupButton');
    const continueRestoreTarget = document.getElementById('continueRestoreTarget');
    const validationMessage = document.getElementById('backupValidationMessage');
    const validationSummary = document.getElementById('backupValidationSummary');
    const continueRestoreConfirm = document.getElementById('continueRestoreConfirm');
    const restoreConfirmation = document.getElementById('restoreConfirmation');
    const importButton = document.getElementById('bootstrapImportButton');
    const importMessage = document.getElementById('bootstrapImportMessage');
    const finishLink = document.getElementById('finishLink');
    let selectedDatabase = 'sqlite';
    let postgresVerified = false;
    let backupVerified = false;

    const mailFields = document.getElementById('mailFields');

    function showPanel(name) {
        // The mail fields belong to the setup form. While skipped they are disabled: not sent, not validated.
        if (name === 'mailStep') mailFields.disabled = false;
        Object.keys(panels).forEach(function(key) {
            if (panels[key]) panels[key].classList.toggle('hidden', key !== name);
        });
    }

    // busy adds a strand progress bar under the message while a long action runs.
    function showMessage(element, text, isError, busy) {
        element.textContent = text || '';
        element.classList.toggle('text-red-600', !!isError);
        element.classList.toggle('text-green-600', !!text && !isError && !busy);
        element.classList.toggle('text-gray-600', !text || !!busy);
        if (busy) {
            const bar = document.createElement('span');
            bar.className = 'vm-strand-progress';
            bar.setAttribute('role', 'progressbar');
            bar.setAttribute('aria-label', 'In progress');
            bar.appendChild(document.createElement('i'));
            element.appendChild(bar);
        }
    }

    function setDatabaseHiddenFields(formData) {
        databaseHiddenFields.innerHTML = '';
        formData.forEach(function(value, key) {
            const input = document.createElement('input');
            input.type = 'hidden';
            input.name = key;
            input.value = value;
            databaseHiddenFields.appendChild(input);
        });
    }

    function setSelectedDatabase(engine) {
        if (engine !== selectedDatabase) {
            postgresVerified = false;
            showMessage(databaseTestMessage, '', false);
            showMessage(databaseConfigMessage, '', false);
        }
        selectedDatabase = engine;
        databaseChoiceButtons.forEach(function(button) {
            const isSelected = button.dataset.databaseChoice === engine;
            button.classList.toggle('is-active', isSelected);
            button.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
        });
    }

    function showDatabaseConfiguration() {
        const isPostgres = selectedDatabase === 'postgres';
        databaseConfigTitle.textContent = isPostgres ? 'Configure PostgreSQL' : 'Configure SQLite';
        databaseConfigDescription.textContent = isPostgres
            ? 'Enter the connection details and confirm they work before continuing.'
            : 'Database and application configuration are generated automatically.';
        postgresSetupForm.classList.toggle('hidden', !isPostgres);
        showMessage(databaseConfigMessage, '', false);
        showPanel('databaseConfigStep');
    }

    function sqliteSetupFormData() {
        const formData = new FormData();
        formData.append('setup_database_engine', 'sqlite');
        return formData;
    }

    function backupFormData(targetMessage) {
        const file = fileInput && fileInput.files ? fileInput.files[0] : null;
        if (!file) {
            showMessage(targetMessage, 'Choose a backup file first.', true);
            return null;
        }
        if (!passwordInput.value) {
            showMessage(targetMessage, 'Enter the backup encryption password.', true);
            return null;
        }
        const formData = new FormData();
        formData.append('backup', file);
        formData.append('backup_password', passwordInput.value);
        return formData;
    }

    document.getElementById('startSetupChoice').addEventListener('click', function() {
        showPanel('databaseChoiceStep');
    });
    document.getElementById('restoreChoice').addEventListener('click', function() {
        showPanel('restoreBackupStep');
    });
    databaseChoiceButtons.forEach(function(button) {
        button.addEventListener('click', function() {
            setSelectedDatabase(button.dataset.databaseChoice || 'sqlite');
        });
    });
    // SQLite needs no settings, so it goes straight on; only PostgreSQL has a configuration step.
    continueDatabaseChoice.addEventListener('click', function() {
        if (selectedDatabase === 'postgres') {
            showDatabaseConfiguration();
            return;
        }
        setDatabaseHiddenFields(sqliteSetupFormData());
        showPanel('gitProvidersStep');
    });

    document.querySelectorAll('.setup-back').forEach(function(button) {
        button.addEventListener('click', function() {
            showPanel(button.dataset.target || 'welcomeStep');
        });
    });

    adminBackButton.addEventListener('click', function() {
        showPanel('mailStep');
    });

    /* Email: optional */
    const mailSecurity = document.getElementById('mailSecurity');
    const mailPort = document.getElementById('mailPort');
    const mailUsername = document.getElementById('mailUsername');
    const mailPassword = document.getElementById('mailPassword');
    const mailBaseUrl = document.getElementById('mailBaseUrl');
    const mailTestTo = document.getElementById('mailTestTo');
    const mailTestMessage = document.getElementById('mailTestMessage');
    const testMailButton = document.getElementById('testMail');
    const mailInputs = mailFields.querySelectorAll('input[form], select[form]');
    mailBaseUrl.value = window.location.origin;

    // Shows the browser's own message at the first field that is wrong.
    function mailFieldsAreValid() {
        mailPassword.required = !!mailUsername.value.trim();
        return Array.prototype.every.call(mailInputs, function(input) { return input.reportValidity(); });
    }
    function leaveMailStep(use) {
        mailFields.disabled = !use;
        document.getElementById('adminEmailHint').classList.toggle('hidden', !use);
        showPanel('adminSetupStep');
    }
    mailSecurity.addEventListener('change', function() {
        mailPort.value = mailSecurity.options[mailSecurity.selectedIndex].dataset.port;
    });
    mailFields.addEventListener('input', function(event) {
        if (event.target !== mailTestTo) showMessage(mailTestMessage, '', false);
    });
    // These fields belong to the form of the last step: Enter must not submit it.
    mailFields.addEventListener('keydown', function(event) {
        if (event.key !== 'Enter' || event.target.tagName !== 'INPUT') return;
        event.preventDefault();
        (event.target === mailTestTo ? testMailButton : document.getElementById('mailNext')).click();
    });
    document.getElementById('mailNext').addEventListener('click', function() {
        if (mailFieldsAreValid()) leaveMailStep(true);
    });
    document.getElementById('mailSkip').addEventListener('click', function() {
        leaveMailStep(false);
    });
    testMailButton.addEventListener('click', function() {
        mailTestTo.required = true;
        const ready = mailFieldsAreValid() && mailTestTo.reportValidity();
        mailTestTo.required = false;
        if (!ready) return;
        const body = { to: mailTestTo.value.trim() };
        mailInputs.forEach(function(input) {
            if (input.name.indexOf('mail_') === 0) body[input.name.slice(5)] = input.value;
        });
        testMailButton.disabled = true;
        showMessage(mailTestMessage, 'Sending the test message...', false, true);
        fetch('/api/setup/test-mail', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
            credentials: 'same-origin'
        })
            .then(function(response) {
                return response.json().catch(function() {
                    return {};
                }).then(function(payload) {
                    if (!response.ok) throw new Error(payload.error || 'The test message could not be sent.');
                    showMessage(mailTestMessage, payload.message, false);
                });
            })
            .catch(function(error) {
                showMessage(mailTestMessage, error.message || 'The test message could not be sent.', true);
            })
            .finally(function() {
                testMailButton.disabled = false;
            });
    });

    document.getElementById('providersBackButton').addEventListener('click', function() {
        if (selectedDatabase === 'postgres') showDatabaseConfiguration();
        else showPanel('databaseChoiceStep');
    });
    // Switching the language reloads the setup in that language, still on this first step.
    document.getElementById('setupLanguage').addEventListener('change', function() {
        const option = this.options[this.selectedIndex];
        if (option && option.dataset.url) window.location.href = option.dataset.url;
    });

    testPostgresButton.addEventListener('click', function() {
        postgresVerified = false;
        testPostgresButton.disabled = true;
        showMessage(databaseConfigMessage, '', false);
        showMessage(databaseTestMessage, 'Testing connection...', false, true);
        fetch('/api/setup/test-database', {
            method: 'POST',
            body: new FormData(postgresSetupForm),
            credentials: 'same-origin'
        })
            .then(function(response) {
                return response.json().catch(function() {
                    return {};
                }).then(function(payload) {
                    if (!response.ok) throw new Error(payload.error || 'Connection failed.');
                    return payload;
                });
            })
            .then(function(payload) {
                postgresVerified = true;
                showMessage(databaseTestMessage, payload.message || 'Database connection succeeded.', false);
            })
            .catch(function(error) {
                showMessage(databaseTestMessage, error.message || 'Connection failed.', true);
            })
            .finally(function() {
                testPostgresButton.disabled = false;
            });
    });

    postgresSetupForm.querySelectorAll('input').forEach(function(input) {
        input.addEventListener('input', function() {
            postgresVerified = false;
            showMessage(databaseTestMessage, '', false);
            showMessage(databaseConfigMessage, '', false);
        });
        input.addEventListener('change', function() {
            postgresVerified = false;
            showMessage(databaseTestMessage, '', false);
            showMessage(databaseConfigMessage, '', false);
        });
    });

    continueDatabaseConfig.addEventListener('click', function() {
        if (selectedDatabase === 'postgres' && !postgresVerified) {
            showMessage(databaseConfigMessage, 'Test the PostgreSQL connection before continuing.', true);
            return;
        }
        setDatabaseHiddenFields(
            selectedDatabase === 'postgres'
                ? new FormData(postgresSetupForm)
                : sqliteSetupFormData()
        );
        showPanel('gitProvidersStep');
    });

    initialSetupForm.addEventListener('submit', function(event) {
        event.preventDefault();
        const submitButton = document.getElementById('finishInitialSetup');
        submitButton.disabled = true;
        showMessage(initialSetupMessage, 'Finishing setup...', false, true);
        fetch(initialSetupForm.action, {
            method: 'POST',
            body: new FormData(initialSetupForm),
            headers: {
                'X-Setup-Wizard': 'true'
            },
            credentials: 'same-origin'
        })
            .then(function(response) {
                return response.json().catch(function() {
                    return {};
                }).then(function(payload) {
                    if (!response.ok) throw new Error(payload.error || payload.message || 'Setup failed.');
                    return payload;
                });
            })
            .then(function(payload) {
                finishLink.href = payload.redirect_url || '/';
                showPanel('finishStep');
            })
            .catch(function(error) {
                showMessage(initialSetupMessage, error.message || 'Setup failed.', true);
            })
            .finally(function() {
                submitButton.disabled = false;
            });
    });

    verifyBackupButton.addEventListener('click', function() {
        const formData = backupFormData(validationMessage);
        if (!formData) return;
        backupVerified = false;
        continueRestoreTarget.classList.add('hidden');
        validationSummary.classList.add('hidden');
        verifyBackupButton.disabled = true;
        showMessage(validationMessage, 'Validating backup...', false, true);
        fetch('/api/bootstrap/backup/verify', {
            method: 'POST',
            body: formData,
            credentials: 'same-origin'
        })
            .then(function(response) {
                return response.json().catch(function() {
                    return {};
                }).then(function(payload) {
                    if (!response.ok) throw new Error(payload.error || 'Backup validation failed.');
                    return payload;
                });
            })
            .then(function(payload) {
                const summary = payload.summary || {};
                backupVerified = true;
                continueRestoreTarget.classList.remove('hidden');
                validationSummary.innerHTML = [
                    '<strong>Backup validation</strong>',
                    '<div class="mt-2 grid gap-2 sm:grid-cols-4">',
                    '<span>Users: ' + (summary.users || 0) + '</span>',
                    '<span>Projects: ' + (summary.projects || 0) + '</span>',
                    '<span>Applications: ' + (summary.applications || 0) + '</span>',
                    '<span>Versions: ' + (summary.versions || 0) + '</span>',
                    '</div>'
                ].join('');
                validationSummary.classList.remove('hidden');
                showMessage(validationMessage, payload.message || 'Backup is valid.', false);
            })
            .catch(function(error) {
                showMessage(validationMessage, error.message || 'Backup validation failed.', true);
            })
            .finally(function() {
                verifyBackupButton.disabled = false;
            });
    });

    continueRestoreTarget.addEventListener('click', function() {
        if (!backupVerified) {
            showMessage(validationMessage, 'Verify backup before restore.', true);
            return;
        }
        showPanel('restoreConfirmStep');  // SQLite is the only restore target, so there is nothing to choose
    });

    continueRestoreConfirm.addEventListener('click', function() {
        showPanel('restoreConfirmStep');
    });

    importButton.addEventListener('click', function() {
        const formData = backupFormData(importMessage);
        if (!formData) return;
        if (!backupVerified) {
            showMessage(importMessage, 'Verify backup before restore.', true);
            return;
        }
        if (restoreConfirmation.value !== 'RESTORE') {
            showMessage(importMessage, 'Type RESTORE to continue.', true);
            return;
        }
        formData.append('restore_confirmation', restoreConfirmation.value);
        importButton.disabled = true;
        showMessage(importMessage, 'Restoring backup...', false, true);
        fetch('/api/bootstrap/backup/import', {
            method: 'POST',
            body: formData,
            credentials: 'same-origin'
        })
            .then(function(response) {
                return response.json().catch(function() {
                    return {};
                }).then(function(payload) {
                    if (!response.ok) throw new Error(payload.error || 'Backup restore failed.');
                    return payload;
                });
            })
            .then(function(payload) {
                finishLink.href = '/login';
                showPanel('finishStep');
                showMessage(importMessage, payload.message || 'Backup restored successfully.', false);
            })
            .catch(function(error) {
                showMessage(importMessage, error.message || 'Backup restore failed.', true);
            })
            .finally(function() {
                importButton.disabled = false;
            });
    });

    [fileInput, passwordInput].forEach(function(input) {
        input.addEventListener(input.type === 'file' ? 'change' : 'input', function() {
            backupVerified = false;
            continueRestoreTarget.classList.add('hidden');
            validationSummary.classList.add('hidden');
            showMessage(validationMessage, '', false);
            showMessage(importMessage, '', false);
        });
    });
})();
