import http from 'k6/http';
import {
    BASE_URL, JSON_HEADERS, BENCH_USER,
    READ_PROJECT_KEY, WRITE_PROJECT_KEY, login, authOptions,
} from './lib.js';

const SEED_TASKS = Number(__ENV.SEED_TASKS || 200);

export const options = {
    vus: 1,
    iterations: 1,
};

function createProject(auth, key, name) {
    const res = http.post(
        `${BASE_URL}/api/projects`,
        JSON.stringify({ key: key, name: name, description: 'Projekat za eksperimentalnu analizu' }),
        auth,
    );
    if (res.status !== 201 && res.status !== 200) {
        throw new Error(`Kreiranje projekta ${key} nije uspelo, status ${res.status}, telo ${res.body}`);
    }
    return res.json('id');
}

export default function () {
    http.post(`${BASE_URL}/api/users/register`, JSON.stringify(BENCH_USER), { headers: JSON_HEADERS });

    const auth = authOptions(login());

    const readProjectId = createProject(auth, READ_PROJECT_KEY, 'Projekat za citanje');
    const writeProjectId = createProject(auth, WRITE_PROJECT_KEY, 'Projekat za upis');

    const priorities = ['LOW', 'MEDIUM', 'HIGH'];
    let created = 0;
    for (let i = 0; i < SEED_TASKS; i++) {
        const res = http.post(
            `${BASE_URL}/api/tasks`,
            JSON.stringify({
                projectId: readProjectId,
                title: `Zadatak ${i + 1}`,
                description: 'Pripremni podatak za merenje performansi',
                priority: priorities[i % priorities.length],
            }),
            auth,
        );
        if (res.status === 201 || res.status === 200) {
            created++;
        }
    }

    console.log(`Projekat za citanje ${readProjectId}, zadataka ${created} od ${SEED_TASKS}`);
    console.log(`Projekat za upis ${writeProjectId}, prazan`);
}
