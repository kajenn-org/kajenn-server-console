import test from 'node:test';
import assert from 'node:assert/strict';
import {Logic} from '../src/kajenn_serverapp_gui/pages/index_aux.js';

const row = {code:'billing', pid:501, can_restart:true, remote:true, state:'enabled'};

async function exercise(t, change, status = 200) {
    const logic = new Logic();
    const data = {view:'applications', restartTarget:'billing', selectedPid:'501'};
    const node = {GET:k => data[k], SET:(k,v) => data[k] = v};
    const posts = [];
    logic.refresh = async () => {};
    t.mock.method(globalThis, 'fetch', async (url, opts) => {
        if (url === '/_server/applications/list')
            return Response.json([{...row, ...change, ...(posts.length ? {pid:502} : {})}]);
        assert.equal(url, '/_server/applications/restart');
        assert.equal(opts.method, 'POST');
        assert.equal(opts.credentials, 'same-origin');
        posts.push(JSON.parse(opts.body));
        return Response.json({code:'billing',state:'restarting'}, {status});
    });
    await logic.restart(node, {code:'billing', pid:'501'});
    assert.equal(data.restarting, false);
    return {posts, message:data.restartStatus};
}

for (const change of [{can_restart:undefined}, {can_restart:false}, {can_restart:'false'},
        {pid:504}, {remote:false}, {state:'disabled'}]) {
    test('no post for ' + JSON.stringify(change), async t => {
        const {posts,message} = await exercise(t, change);
        assert.deepEqual(posts, []);
        assert.match(message, /No request sent/);
    });
}
for (const status of [403, 404, 409, 503]) {
    test('no retry on ' + status, async t => {
        const {posts,message} = await exercise(t, {}, status);
        assert.deepEqual(posts, [{code:'billing'}]);
        assert.match(message, new RegExp('HTTP ' + status));
    });
}
test('checks replacement PID after acceptance', async t => {
    const {posts,message} = await exercise(t, {});
    assert.deepEqual(posts, [{code:'billing'}]);
    assert.match(message, /Back online · PID 502/);
});
