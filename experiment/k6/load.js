import http from 'k6/http';
import { check } from 'k6';
import { Trend } from 'k6/metrics';
import { BASE_URL, login, authOptions, findProjects } from './lib.js';

const CONFIG = __ENV.CONFIG || 'nepoznato';
const SCENARIO = __ENV.SCENARIO || 'scenario1';
const RATE = Number(__ENV.RATE || 15);
const DURATION = __ENV.DURATION || '3m';

const statusesTrend = new Trend('ep_statuses', true);
const projectsTrend = new Trend('ep_projects', true);
const tasksTrend = new Trend('ep_tasks', true);
const createTrend = new Trend('ep_create_task', true);

export const options = {
    scenarios: {
        load: {
            executor: 'constant-arrival-rate',
            rate: RATE,
            timeUnit: '1s',
            duration: DURATION,
            preAllocatedVUs: Number(__ENV.PRE_VUS || 50),
            maxVUs: Number(__ENV.MAX_VUS || 400),
        },
    },
    thresholds: {
        http_req_failed: [{ threshold: 'rate<0.05', abortOnFail: false }],
    },
    summaryTrendStats: ['avg', 'min', 'med', 'p(95)', 'p(99)', 'max'],
    setupTimeout: '2m',
};

export function setup() {
    const token = login();
    const projects = findProjects(token);
    return { token, ...projects };
}

function record(res, trend, name) {
    trend.add(res.timings.duration);
    check(res, { [`${name} uspesan`]: (r) => r.status >= 200 && r.status < 300 });
}

export default function (data) {
    const auth = authOptions(data.token);

    record(http.get(`${BASE_URL}/api/task-statuses`, auth), statusesTrend, 'statuses');
    record(http.get(`${BASE_URL}/api/projects/my`, auth), projectsTrend, 'projects');
    record(http.get(`${BASE_URL}/api/tasks/project/${data.readProjectId}`, auth), tasksTrend, 'tasks');

    if (__ITER % 10 === 0) {
        const res = http.post(
            `${BASE_URL}/api/tasks`,
            JSON.stringify({
                projectId: data.writeProjectId,
                title: `Zadatak pod opterecenjem ${__VU}-${__ITER}`,
                description: 'Kreiran tokom merenja',
                priority: 'MEDIUM',
            }),
            auth,
        );
        record(res, createTrend, 'create_task');
    }
}

export function handleSummary(data) {
    const name = `results/${CONFIG}-${SCENARIO}-${__ENV.RUN_ID || 'run'}.json`;
    return {
        [name]: JSON.stringify(data, null, 2),
        stdout: summaryLine(data),
    };
}

function summaryLine(data) {
    const m = data.metrics;
    const pick = (key, stat) => (m[key] && m[key].values[stat] !== undefined ? m[key].values[stat].toFixed(1) : '-');
    const rows = [
        ['statuses', 'ep_statuses'],
        ['projects', 'ep_projects'],
        ['tasks', 'ep_tasks'],
        ['create_task', 'ep_create_task'],
    ];
    let out = `\nkonfiguracija ${CONFIG}, ${SCENARIO}, ponuđena stopa ${RATE}/s\n`;
    out += 'krajnja tacka'.padEnd(16) + 'srednje'.padStart(10) + 'medijana'.padStart(10) + 'p95'.padStart(10) + 'p99'.padStart(10) + '\n';
    for (const [label, key] of rows) {
        out += label.padEnd(16)
            + pick(key, 'avg').padStart(10)
            + pick(key, 'med').padStart(10)
            + pick(key, 'p(95)').padStart(10)
            + pick(key, 'p(99)').padStart(10) + '\n';
    }
    const reqs = m.http_reqs ? m.http_reqs.values.count : 0;
    const rate = m.http_reqs ? m.http_reqs.values.rate.toFixed(2) : '-';
    const failed = m.http_req_failed ? (m.http_req_failed.values.rate * 100).toFixed(2) : '-';
    out += `\nzahteva ukupno ${reqs}, propusna moc ${rate}/s, neuspesnih ${failed}%\n`;
    return out;
}
