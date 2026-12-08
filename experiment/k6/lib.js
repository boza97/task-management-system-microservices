import http from 'k6/http';

export const BASE_URL = __ENV.BASE_URL || 'http://localhost:8080';

export const JSON_HEADERS = { 'Content-Type': 'application/json' };

export const BENCH_USER = {
    email: 'bench@tms.local',
    password: 'benchmark123',
    firstName: 'Bench',
    lastName: 'User',
};

export const READ_PROJECT_KEY = 'BENCHR';
export const WRITE_PROJECT_KEY = 'BENCHW';

export function login() {
    const res = http.post(
        `${BASE_URL}/api/auth/login`,
        JSON.stringify({ email: BENCH_USER.email, password: BENCH_USER.password }),
        { headers: JSON_HEADERS },
    );
    if (res.status !== 200) {
        throw new Error(`Prijava nije uspela, status ${res.status}, telo ${res.body}`);
    }
    return res.json('token');
}

export function authOptions(token) {
    return { headers: { ...JSON_HEADERS, Authorization: `Bearer ${token}` } };
}

export function findProjects(token) {
    const res = http.get(`${BASE_URL}/api/projects/my`, authOptions(token));
    if (res.status !== 200) {
        throw new Error(`Citanje projekata nije uspelo, status ${res.status}`);
    }
    const all = res.json();
    const read = all.find((p) => p.key === READ_PROJECT_KEY);
    const write = all.find((p) => p.key === WRITE_PROJECT_KEY);
    if (!read || !write) {
        throw new Error('Projekti za merenje nisu pronadjeni, pokreni prepare.js');
    }
    return { readProjectId: read.id, writeProjectId: write.id };
}
