const fields = {
    kajenn_process_pid: ['Process ID', 1, ''],
    kajenn_process_cpu_seconds_total: ['CPU time since start', 1, ' s'],
    kajenn_process_resident_memory_bytes: ['Resident memory', 1048576, ' MiB'],
    kajenn_process_open_fds: ['Open file descriptors', 1, ''],
    kajenn_requests_in_flight: ['Requests in flight', 1, ''],
    kajenn_sessions_created_total: ['Sessions created', 1, ''],
    kajenn_startup_duration_seconds: ['Startup time', 1, ' s']
};

function readings(text) {
    const rows = [];
    for (const line of text.split('\n')) {
        const match = /^(kajenn_\w+)(?:\{[^}]*\})?\s+(\S+)/.exec(line);
        if (!match || !fields[match[1]] || !Number.isFinite(Number(match[2]))) continue;
        const [name, scale, unit] = fields[match[1]];
        rows.push({name, value: (Number(match[2]) / scale).toLocaleString(undefined,
            {maximumFractionDigits: 2}) + unit});
    }
    return rows;
}

const sources = {
    applications: ['applications/list', 'SERVER_ADMIN', rows => rows.map(row => ({
        code: row.code, mount: '/' + row.mount, state: row.state, pid: String(row.pid ?? ''),
        restartTarget: eligible(row) ? row.code : ''
    }))],
    databases: ['databases/list', 'SERVER_ADMIN', rows => rows.map(({name, owner, handler_class}) =>
        ({name, owner: owner || 'Server', handler: handler_class.split('.').pop()}))],
    metrics: ['metrics', 'SERVER_METRICS', readings]
};

async function read(path) {
    const start = performance.now();
    const response = await fetch('/_server/' + path, {
        credentials: 'same-origin', redirect: 'error', cache: 'no-store',
        signal: AbortSignal.timeout(6000)
    });
    const text = await response.text();
    return {status: response.status, text, ms: Math.round(performance.now() - start)};
}

function eligible(row) {
    return row.can_restart === true && row.remote === true && row.state === 'enabled'
        && Number.isSafeInteger(row.pid) && row.pid > 0 && typeof row.code === 'string'
        && row.code.length > 0 && !['_server', '_auth'].includes(row.code);
}

export class Logic {
    async restart(node, {code, pid}) {
        if (!code || !pid || node.GET('restarting') || node.GET('pending')
            || node.GET('view') !== 'applications' || node.GET('restartTarget') !== code
            || node.GET('selectedPid') !== pid) return;
        const status = text => node.SET('restartStatus', code + ' · ' + text);
        const current = async () => {
            const result = await read('applications/list');
            if (result.status !== 200) return null;
            return JSON.parse(result.text).find(row => row.code === code);
        };
        node.SET('restarting', true);
        let submitted = false;
        try {
            const before = await current();
            if (!before || !eligible(before) || String(before.pid) !== String(pid)
                || node.GET('restartTarget') !== code || node.GET('view') !== 'applications') {
                return status('Selection or permission changed. No request sent.');
            }
            submitted = true;
            const response = await fetch('/_server/applications/restart', {
                method: 'POST', credentials: 'same-origin', redirect: 'error',
                headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code}),
                signal: AbortSignal.timeout(6000)
            });
            if (!response.ok) return status('HTTP ' + response.status + ' · restart not confirmed.');
            const reply = await response.json();
            if (reply.code !== code || reply.state !== 'restarting') return status('Unexpected response. Check status.');
            status('Accepted. Waiting for the new process…');
            for (let i = 0; i < 10; i++) {
                await new Promise(resolve => setTimeout(resolve, 1000));
                const after = await current();
                if (!after) break;
                if (eligible(after) && after.pid !== before.pid) return status('Back online · PID ' + after.pid);
            }
            status('Accepted. Return not verified. Refresh to check.');
        } catch {
            status(submitted ? 'Outcome unknown. Check before retrying.' : 'Check failed. No request sent.');
        } finally {
            node.SET('restarting', false);
            await this.refresh(node);
        }
    }


    async refresh(node) {
        const view = node.GET('view') || 'overview';
        const generation = this.generation = (this.generation || 0) + 1;
        const Bag = this.page.data.constructor;
        const set = (key, value) => {
            if (generation === this.generation) node.SET(key, value);
        };
        function table(key, items) {
            const rows = new Bag();
            items.forEach((item, i) => rows.setItem('r' + i, new Bag(item)));
            set(key, rows);
        }
        set('pending', true);
        set('restartTarget', '');
        set('selectedPid', '');
        set('entries', '');
        set('warning', '');
        set('updated', 'Checking…');
        for (const key of ['sections', ...Object.keys(sources)]) table(key, []);
        try {
            const session = await fetch('/_auth/session_state', {
                credentials: 'same-origin', redirect: 'error', cache: 'no-store',
                signal: AbortSignal.timeout(6000)
            });
            const identity = session.ok && (await session.json()).identity;
            set('identity', identity || '');
            if (!identity) {
                set('warning', 'Session unavailable. Sign in again and reopen the console.');
                return;
            }
            if (view === 'overview') {
                await Promise.all(['healthz', 'livez', 'readyz'].map(async key => {
                    let result;
                    try { result = await read('k8s/' + key); } catch { result = null; }
                    const ok = result?.status === 200 && result.text.trim() === 'ok';
                    set(key + '.state', ok ? 'OK' : result?.status === 503 ? 'Not ready' : 'Unavailable');
                    set(key + '.detail', result ? 'HTTP ' + result.status + ' · ' + result.ms + ' ms' : 'No response');
                }));
                const descriptor = await read('');
                const {sections} = JSON.parse(descriptor.text);
                table('sections', sections.map(name => ({name, path: '/_server/' + name})));
                set('summary', sections.length + ' registered sections · Access depends on your permissions');
            } else if (Object.hasOwn(sources, view)) {
                const [path, permission, project] = sources[view];
                const result = await read(path);
                if ([401, 403].includes(result.status)) {
                    set('entries', 'Access restricted. This view requires ' + permission + '.');
                    return;
                }
                if (result.status !== 200) throw new Error();
                const items = project(view === 'metrics' ? result.text : JSON.parse(result.text));
                table(view, items);
                set('entries', items.length ? items.length + ' entries' : 'No entries available.');
            }
        } catch {
            set('warning', 'Unable to read the server API. Check the connection and refresh.');
        } finally {
            set('updated', 'Last check · ' + new Date().toLocaleTimeString());
            set('pending', false);
        }
    }
}
