import { bucket, defineRailway, github, postgres, project, redis, service, volume } from "railway/iac";

export default defineRailway(() => {
  const math_papers = github("mesuef1974/math_papers", { branch: "main", checkSuites: true });

  const Postgres = postgres("Postgres", { region: "europe-west4-drams3a" });
  Postgres.deploy = { multiRegionConfig: { "europe-west4-drams3a": { numReplicas: 1 } } };
  // بلا وكيل TCP عام (قرار المالك 2026-12-16): الوصول من خارج الشبكة الخاصة بنفق `railway connect Postgres --tunnel-only`.
  Postgres.networking = { privateNetworkEndpoint: "postgres" };
  const Redis = redis("Redis", { region: "europe-west4-drams3a" });
  Redis.deploy = { multiRegionConfig: { "europe-west4-drams3a": { numReplicas: 1 } }, startCommand: "/bin/sh -c \"rm -rf $RAILWAY_VOLUME_MOUNT_PATH/lost+found/ && exec docker-entrypoint.sh redis-server --requirepass $REDIS_PASSWORD --save 60 1 --dir $RAILWAY_VOLUME_MOUNT_PATH\"" };
  Redis.networking = { privateNetworkEndpoint: "redis" };
  const postgresVolume = volume("postgres-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "europe-west4-drams3a", sizeMB: 50000 });
  const redisVolume = volume("redis-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "europe-west4-drams3a", sizeMB: 50000 });
  const arrangedCart = bucket("arranged-cart", { region: "ams" });
  const web = service("web", {
    source: math_papers,
    build: { buildEnvironment: "V3", builder: "DOCKERFILE", dockerfilePath: "Dockerfile" },
    start: "bash scripts/railway-release.sh",
    healthcheck: "/health/",
    healthcheckTimeout: 120,
    // نص واحد كما في الخدمة؛ المصفوفة ذات العنصرين لم يُعرف كيف ينفّذها Railway (البطاقة 20261204-53d7fb).
    preDeploy: "bash scripts/railway-predeploy.sh",
    replicas: { "europe-west4-drams3a": 1 },
    deploy: { preDeployTimeoutSeconds: 300, restartPolicyMaxRetries: 5 },
  });
  // العامل Celery (scripts/railway-worker.sh): بلا فحص HTTP، وبلا preDeploy لأن الهجرات لخدمة الويب وحدها.
  const worker = service("worker", {
    source: math_papers,
    build: { buildEnvironment: "V3", builder: "DOCKERFILE", dockerfilePath: "Dockerfile" },
    start: "bash scripts/railway-worker.sh",
    replicas: { "europe-west4-drams3a": 1 },
    deploy: { restartPolicyMaxRetries: 5 },
  });

  return project("math-papers", {
    variables: { managed: false },
    resources: [Postgres, Redis, web, worker, postgresVolume, redisVolume, arrangedCart],
  });
});
