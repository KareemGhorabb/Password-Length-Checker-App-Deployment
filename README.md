# Password Strength Checker: One Service, Four Ways

A small self-hosted web service that scores a password, explains the result, and by design **never stores or logs it**. The same service is deployed four ways: on virtual machines, in containers, on Kubernetes, and as a hybrid of all three, then compared using our own measurements.

**Course:** CET 322 Introduction to Cloud Computing, Faculty of Engineering Technology, Elsewedy University of Technology (2026/2027)
**Track:** D, Cybersecurity

---

## Contents

- [The service](#the-service)
- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [Configuration](#configuration)
- [Stage 1: Virtual machines](#stage-1-virtual-machines)
- [Stage 2: Containers](#stage-2-containers)
- [Stage 3: Kubernetes](#stage-3-kubernetes)
- [Stage 4: Hybrid](#stage-4-hybrid)
- [Measurements](#measurements)
- [Safety rules](#safety-rules)
- [Team](#team)
- [Status](#status)

---

## The service

| Component | Technology | Role |
|---|---|---|
| Web application | Node.js (Express) | Serves a single-page interface and scores passwords |
| Data store | PostgreSQL | Holds a common-password list and anonymous usage statistics |

**Endpoints**

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/check` | Scores the password sent in the request body |
| `GET` | `/api/stats` | Returns anonymous statistics, including the number of checks performed |
| `GET` | `/health` | Returns 200 when the application is running |

**Scoring** uses length, character variety, simple patterns (repeats, sequences) and a lookup in the common-password list.

**What is stored.** The database has two tables:

- `common_passwords`: an openly published top-10,000 list (source: _[name and link of the list used]_).
- `check_log`: time, length, score and a found-in-list flag.

No password and no password hash is ever stored. The password travels only in a `POST` body, so it never appears in a URL or in the web server's access log, and the application does not log it.

## Architecture

```
Browser --HTTP--> Nginx --> Node.js app (Express) --SQL--> PostgreSQL
                            scores the password            common_passwords
                            (never stores it)              check_log (statistics only)
```

The same service in four deployments:

| Model | Application | Database |
|---|---|---|
| Virtual machine | `app-vm`: Nginx + Node.js (Express) | `db-vm` (Ubuntu Server, host-only network) |
| Containers | Application container | PostgreSQL container with a volume, same Docker network |
| Kubernetes | Deployment (2 replicas) + Service on minikube | Database Pod |
| Hybrid | Deployment on minikube, using the Stage 2 image | `db-vm` from Stage 1, reached by its IP address |

## Repository layout

```
.
├── app/              Node.js application and its Dockerfile
│   ├── public/       Single-page interface
│   ├── server.js
│   ├── package.json
│   ├── package-lock.json
│   └── Dockerfile
├── db/               schema.sql and seed.sql (common-password list)
├── vm/               Stage 1: INSTALL.md and setup scripts
├── k8s/              Stage 3 manifests
│   └── hybrid/       Stage 4 manifests
├── measurements/     Timing scripts and raw results
├── docs/             Diagrams and screenshots
├── .env.example
└── README.md
```

## Configuration

The application reads its settings from environment variables, so the same code runs unchanged in all four deployments. Copy `.env.example` to `.env` and fill in the values. **Never commit `.env`.**

| Variable | Meaning | Example |
|---|---|---|
| `DB_HOST` | Database address | `192.168.56.11` |
| `DB_PORT` | Database port | `5432` |
| `DB_NAME` | Database name | `pwcheck` |
| `DB_USER` | Database user (least privilege) | `pwcheck` |
| `DB_PASSWORD` | Database password | _set locally_ |
| `PORT` | Port the application listens on | `3000` |

## Stage 1: Virtual machines

Two Ubuntu Server VMs on VirtualBox. Each has two network adapters: NAT for package downloads and Host-only (static IP) for everything else.

| VM | Runs | Host-only IP |
|---|---|---|
| `app-vm` | Nginx (reverse proxy) + Node.js application | `192.168.56.10` |
| `db-vm` | PostgreSQL | `192.168.56.11` |

Full, repeatable steps are in [`vm/INSTALL.md`](vm/INSTALL.md). In short:

1. Create the VMs and set the static host-only IPs.
2. On `db-vm`, run `vm/setup-db-vm.sh`: installs PostgreSQL, loads `db/schema.sql` and `db/seed.sql`, creates the application user, and allows connections only from `192.168.56.0/24`.
3. On `app-vm`, run `vm/setup-app-vm.sh`: installs Node.js, the application and an Nginx reverse proxy, and starts the application as a systemd service.
4. Open `http://192.168.56.10` in the host browser.

## Stage 2: Containers

Two containers on one Docker network, with the data kept in a volume.

```bash
docker network create pwcheck-net
docker volume create pwcheck-pgdata

# Database
docker run -d --name pwcheck-db --network pwcheck-net \
  -e POSTGRES_DB=pwcheck -e POSTGRES_USER=pwcheck -e POSTGRES_PASSWORD="$DB_PASSWORD" \
  -v pwcheck-pgdata:/var/lib/postgresql/data \
  -v "$PWD/db/schema.sql":/docker-entrypoint-initdb.d/01-schema.sql:ro \
  -v "$PWD/db/seed.sql":/docker-entrypoint-initdb.d/02-seed.sql:ro \
  postgres:16

# Application
docker build -t pwcheck-app:1.0 ./app
docker run -d --name pwcheck-app --network pwcheck-net -p 8080:3000 \
  -e DB_HOST=pwcheck-db -e DB_PORT=5432 -e DB_NAME=pwcheck \
  -e DB_USER=pwcheck -e DB_PASSWORD="$DB_PASSWORD" \
  pwcheck-app:1.0
```

Open `http://localhost:8080`. To check that the data survives, note `GET /api/stats`, run `docker restart pwcheck-db pwcheck-app`, and check again.

## Stage 3: Kubernetes

A local minikube cluster runs the application as a Deployment with two replicas behind a Service.

```bash
minikube start
minikube image load pwcheck-app:1.0
kubectl create secret generic pwcheck-db --from-literal=DB_PASSWORD="$DB_PASSWORD"   # never committed
kubectl apply -f k8s/
kubectl get pods
minikube service pwcheck-app --url
```

**Self-healing:** delete a Pod and watch it being replaced.

```bash
kubectl delete pod <pod-name>
kubectl get pods -w
```

**Scaling:** from two replicas to four with one command.

```bash
kubectl scale deployment pwcheck-app --replicas=4
```

## Stage 4: Hybrid

The application runs on Kubernetes (Stage 3 cluster, Stage 2 image) and connects to the database on `db-vm` (Stage 1) by its IP address. No application code changes: only `DB_HOST` differs.

```bash
# 1. Check that the cluster can reach the database VM
kubectl run nettest -it --rm --image=busybox --restart=Never -- nc -zv 192.168.56.11 5432

# 2. Deploy
kubectl apply -f k8s/hybrid/

# 3. Prove the data outlives the Pods: note /api/stats, delete the Pods, check again
kubectl delete pods -l app=pwcheck-app
```

Design reasoning: the database stays on a virtual machine because it holds the persistent state and is managed separately from the application. The application runs in containers on Kubernetes so that it can be replicated, replaced and scaled. See the diagram in [`docs/`](docs/).

## Measurements

Measured by the team on the same machine. Definitions: **time to start** is the time from the start command until `GET /health` returns 200; **idle memory** is taken shortly after start-up. Raw data and scripts are in [`measurements/`](measurements/).

| Measure | VM | Containers | Kubernetes | Hybrid |
|---|---|---|---|---|
| Time to start the service | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| Disk space used | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| Memory used when idle | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| Behaviour when the application is stopped | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| Effort to run four copies of the application | _TBD_ | _TBD_ | _TBD_ | _TBD_ |

## Safety rules

- Only made-up test passwords are used, never real ones.
- All work runs on machines owned and operated by the team. No scanning or attacking of other networks.
- No real credentials in the repository: only `.env.example` is committed.
- The common-password list is openly published and is cited above.

## Team

| Member | Role |
|---|---|
| Kareem Hossam | Team lead |
| Nada Karam | Application developer |
| Maryam Eladawy | VM engineer |
| Abanoub Fawzy | Container engineer |
| Jana Nasser | Kubernetes engineer |
| Mostafa Salah | Integration and measurement lead |

Documentation and demonstration duties are shared by all members.

## Status

- [x] Proposal approved
- [ ] Stage 1: virtual machines
- [ ] Stage 2: containers
- [ ] Stage 3: Kubernetes
- [ ] Stage 4: hybrid
- [ ] Measurements complete
- [ ] Report and backup video
