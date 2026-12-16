/* global __ENV */ // k6 runtime global
// API under load: create runs (unique Idempotency-Key, plus some repeats) and read them back.
// The worker is stopped during this test so only the API and Postgres are measured.
// docker run --rm --network sra_default -v "$PWD/loadtest:/s" grafana/k6:1.4.2 run /s/api.js
import http from "k6/http";
import exec from "k6/execution";
import { check } from "k6";
import { Counter } from "k6/metrics";

const API = __ENV.API_URL || "http://api:8000";
const replays = new Counter("idempotent_replays");

export const options = {
  scenarios: {
    create: { executor: "constant-arrival-rate", rate: 50, timeUnit: "1s", duration: "60s", preAllocatedVUs: 30, maxVUs: 100, exec: "create" },
    read: { executor: "constant-arrival-rate", rate: 150, timeUnit: "1s", duration: "60s", preAllocatedVUs: 30, maxVUs: 100, exec: "read" },
  },
  thresholds: {
    http_req_failed: ["rate<0.001"],
    "http_req_duration{scenario:create}": ["p(95)<150"],
    "http_req_duration{scenario:read}": ["p(95)<150"],
  },
};

const LEADS = [
  { company: "Harborstack", domain: "harborstack.test" },
  { company: "Quillflow", domain: "quillflow.test" },
];

export function create() {
  const n = exec.scenario.iterationInTest;
  // One request in five repeats the previous key: the API must return the same run, not a new one.
  const key = `load-${n % 5 === 0 && n > 0 ? n - 1 : n}`;
  const res = http.post(`${API}/api/runs`, JSON.stringify({ leads: LEADS, prompt_set: "v2" }), {
    headers: { "content-type": "application/json", "Idempotency-Key": key },
  });
  if (res.status === 200) replays.add(1);
  check(res, { "201 or 200": (r) => r.status === 201 || r.status === 200 });
}

export function read() {
  const res = http.get(`${API}/api/runs`);
  check(res, { "200": (r) => r.status === 200 });
}
