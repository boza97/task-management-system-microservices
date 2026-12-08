import http from 'k6/http';
import { check } from 'k6';
import { Trend } from 'k6/metrics';
import { BASE_URL, login, authOptions, findProjects } from './lib.js';

const CONFIG = __ENV.CONFIG || 'nepoznato';
const SCENARIO = __ENV.SCENARIO || 'scenario2';
const RATES = (__ENV.RATES || '25,50,75,100,150,200,300,400,600,800,1000')
    .split(',')
    .map((value) => Number(value.trim()))
    .filter((value) => value > 0);
const STAGE_DURATION = __ENV.STAGE_DURATION || '30s';
const TRANSITION = __ENV.TRANSITION || '2s';
const START_RATE = RATES[0];

const tasksTrend = new Trend('ep_tasks', true);

function buildStages() {
    const stages = [];
    for (const target of RATES) {
        stages.push({ target: target, duration: TRANSITION });
        stages.push({ target: target, duration: STAGE_DURATION });
    }
    return stages;
}

export const options = {
    scenarios: {
        ramp: {
            executor: 'ramping-arrival-rate',
            startRate: START_RATE,
            timeUnit: '1s',
            preAllocatedVUs: Number(__ENV.PRE_VUS || 100),
            maxVUs: Number(__ENV.MAX_VUS || 800),
            stages: buildStages(),
        },
    },
    summaryTrendStats: ['avg', 'min', 'med', 'p(95)', 'p(99)', 'max'],
    setupTimeout: '2m',
};

export function setup() {
    const token = login();
    const projects = findProjects(token);
    return { token, ...projects };
}

export default function (data) {
    const auth = authOptions(data.token);
    const res = http.get(`${BASE_URL}/api/tasks/project/${data.readProjectId}`, auth);
    tasksTrend.add(res.timings.duration);
    check(res, { 'tasks uspesan': (r) => r.status >= 200 && r.status < 300 });
}

export function handleSummary(data) {
    const name = `results/${CONFIG}-${SCENARIO}-${__ENV.RUN_ID || 'run'}.json`;
    return { [name]: JSON.stringify(data, null, 2) };
}
