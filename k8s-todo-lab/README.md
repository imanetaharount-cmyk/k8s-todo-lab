# 🚀 k8s-todo-lab — Kubernetes by doing

Un lab complet pour apprendre Kubernetes **sans cloud provider**, du Docker basique jusqu'à Helm.

## Stack

| Composant | Techno |
|-----------|--------|
| API       | FastAPI (Python) |
| Base de données | PostgreSQL 16 |
| Containerisation | Docker multi-stage |
| Orchestration | Kubernetes (minikube) |
| Package manager K8s | Helm (étape bonus) |
| CI | GitHub Actions → ghcr.io |

---

## Prérequis

```bash
# Vérifie que tout est installé
docker --version          # >= 24
minikube version          # >= 1.32
kubectl version --client  # >= 1.28
helm version              # >= 3.14  (pour l'étape bonus)
```

Installer minikube : https://minikube.sigs.k8s.io/docs/start/

---

## ÉTAPE 1 — L'app tourne en Docker pur

**Objectif** : comprendre l'image avant de parler de K8s.

```bash
# Build de l'image
docker build -t todo-api:v1 .

# Lance un Postgres local pour tester
docker network create todo-net

docker run -d \
  --name postgres \
  --network todo-net \
  -e POSTGRES_DB=tododb \
  -e POSTGRES_USER=todo \
  -e POSTGRES_PASSWORD=secret \
  postgres:16-alpine

# Lance l'API connectée à ce Postgres
docker run -d \
  --name todo-api \
  --network todo-net \
  -p 8000:8000 \
  -e DB_HOST=postgres \
  -e DB_USER=todo \
  -e DB_PASSWORD=secret \
  -e DB_NAME=tododb \
  todo-api:v1

# Test
curl http://localhost:8000/healthz
curl -X POST http://localhost:8000/todos \
  -H "Content-Type: application/json" \
  -d '{"title": "Apprendre Kubernetes"}'
curl http://localhost:8000/todos

# Nettoie
docker rm -f todo-api postgres
docker network rm todo-net
```

🧠 **Ce que tu apprends** : image multi-stage, variables d'env, networking Docker, healthchecks.

---

## ÉTAPE 2 — Premier déploiement K8s (sans Postgres)

**Objectif** : comprendre Deployment, Pod, Service, kubectl.

```bash
# Démarre minikube
minikube start --cpus=2 --memory=2048

# ⚠️ IMPORTANT : pointe Docker vers le daemon de minikube
#    Ça permet de builder l'image directement dans minikube (pas de registry)
eval $(minikube docker-env)

# Build l'image DANS minikube
docker build -t todo-api:v1 .

# Crée le namespace
kubectl apply -f k8s/base/00-namespace.yaml

# Vérifie
kubectl get namespaces | grep todo

# Applique ConfigMap + Secret
kubectl apply -f k8s/base/01-configmap.yaml

# Vérifie le ConfigMap
kubectl get configmap -n todo-lab
kubectl describe configmap todo-config -n todo-lab

# Pour l'instant, lance l'API seule (sans Postgres → /readyz échouera, c'est normal)
kubectl apply -f k8s/base/02-deployment.yaml
kubectl apply -f k8s/base/03-service.yaml

# Observe les pods
kubectl get pods -n todo-lab
kubectl get pods -n todo-lab -w          # -w = watch en temps réel

# Lis les logs
kubectl logs -n todo-lab -l app=todo-api
kubectl logs -n todo-lab -l app=todo-api -f   # follow

# Accède à l'app
minikube service todo-api-svc -n todo-lab     # ouvre dans le navigateur
# ou
kubectl port-forward svc/todo-api-svc 8080:80 -n todo-lab
curl http://localhost:8080/healthz
```

🧠 **Ce que tu apprends** : namespace, Deployment, ReplicaSet, Pod, Service NodePort, kubectl basics.

---

## ÉTAPE 3 — Ajouter Postgres avec un PersistentVolume

**Objectif** : comprendre PVC, volumes, DNS interne.

```bash
# Déploie Postgres (PVC + Deployment + Service)
kubectl apply -f k8s/postgres/postgres.yaml

# Observe le PVC (doit passer en Bound)
kubectl get pvc -n todo-lab
kubectl get pv                               # PersistentVolume auto-créé par minikube

# Attends que Postgres soit Ready
kubectl get pods -n todo-lab -w

# Maintenant l'API peut se connecter — redémarre les pods
kubectl rollout restart deployment/todo-api -n todo-lab

# Vérifie la readiness probe
kubectl describe pod -n todo-lab -l app=todo-api | grep -A5 Conditions

# Test complet
kubectl port-forward svc/todo-api-svc 8080:80 -n todo-lab &
curl -X POST http://localhost:8080/todos -H "Content-Type: application/json" \
  -d '{"title": "Comprendre les PVC"}'
curl http://localhost:8080/todos

# Vérifie que les données persistent : supprime le pod (il sera recréé)
kubectl delete pod -n todo-lab -l app=postgres
kubectl get pods -n todo-lab -w      # Postgres redémarre
curl http://localhost:8080/todos     # les todos sont toujours là ✅
```

🧠 **Ce que tu apprends** : PVC/PV, StorageClass, DNS interne K8s (`postgres-svc`), liveness vs readiness probes.

---

## ÉTAPE 4 — Scaling et Rolling Update

**Objectif** : comprendre le scaling horizontal et les mises à jour sans downtime.

```bash
# Regarde les pods actuels
kubectl get pods -n todo-lab

# Scale à 4 replicas
kubectl scale deployment/todo-api --replicas=4 -n todo-lab
kubectl get pods -n todo-lab -w

# Vérifie que le trafic est distribué (chaque pod a un nom différent dans les logs)
kubectl logs -n todo-lab -l app=todo-api --prefix=true | head -20

# Simule une mise à jour : build une v2
# (modifie app/main.py — ex: ajoute "version": "2.0" dans /healthz)
eval $(minikube docker-env)
docker build -t todo-api:v2 .

# Met à jour le Deployment
kubectl set image deployment/todo-api todo-api=todo-api:v2 -n todo-lab

# Observe le rolling update en temps réel
kubectl rollout status deployment/todo-api -n todo-lab
kubectl get pods -n todo-lab -w

# Historique des déploiements
kubectl rollout history deployment/todo-api -n todo-lab

# Rollback vers v1 si besoin
kubectl rollout undo deployment/todo-api -n todo-lab
kubectl rollout status deployment/todo-api -n todo-lab
```

🧠 **Ce que tu apprends** : scaling horizontal, RollingUpdate strategy, rollback, zero-downtime deployment.

---

## ÉTAPE 5 — Ingress (routing HTTP)

**Objectif** : comprendre le routing HTTP, remplacer NodePort par Ingress.

```bash
# Active l'addon ingress de minikube
minikube addons enable ingress

# Attends que le controller soit prêt (namespace ingress-nginx)
kubectl get pods -n ingress-nginx -w

# Déploie l'Ingress
kubectl apply -f k8s/ingress/ingress.yaml

# Ajoute todo.local dans /etc/hosts
echo "$(minikube ip)  todo.local" | sudo tee -a /etc/hosts

# Test
curl http://todo.local/todos
curl http://todo.local/healthz
```

🧠 **Ce que tu apprends** : Ingress controller (nginx), virtual hosting, routing par path.

---

## ÉTAPE 6 (BONUS) — Helm

**Objectif** : comprendre pourquoi Helm existe et comment templater des manifests.

```bash
# Installe Helm si pas encore fait
# https://helm.sh/docs/intro/install/

# Vérifie la syntaxe du chart
helm lint k8s/helm/todo-app

# Génère les manifests sans déployer (dry-run)
helm template todo k8s/helm/todo-app --namespace todo-lab

# Déploie avec Helm
helm install todo k8s/helm/todo-app --namespace todo-lab

# Liste les releases Helm
helm list -n todo-lab

# Mise à jour avec un nouveau tag d'image
helm upgrade todo k8s/helm/todo-app --set image.tag=v2 -n todo-lab

# Rollback Helm
helm rollback todo 1 -n todo-lab

# Désinstalle proprement (supprime tous les objets K8s créés)
helm uninstall todo -n todo-lab
```

🧠 **Ce que tu apprends** : templating Helm, release management, values override, différence avec kubectl apply.

---

## Commandes kubectl essentielles (cheat sheet)

```bash
# ── Infos générales ──────────────────────────────────────────────────────────
kubectl get all -n todo-lab                    # tout voir d'un coup
kubectl get pods -n todo-lab -o wide           # avec IP et node
kubectl describe pod <nom-du-pod> -n todo-lab  # détails + events

# ── Logs ─────────────────────────────────────────────────────────────────────
kubectl logs <pod> -n todo-lab
kubectl logs <pod> -n todo-lab --previous      # logs du container crashé
kubectl logs -n todo-lab -l app=todo-api -f    # follow tous les pods du label

# ── Exec dans un pod (comme docker exec) ─────────────────────────────────────
kubectl exec -it <pod> -n todo-lab -- /bin/sh

# ── Debug réseau depuis un pod temporaire ────────────────────────────────────
kubectl run debug --image=curlimages/curl -it --rm -n todo-lab -- sh
# Dans le pod : curl http://todo-api-svc/healthz

# ── Accès rapide sans Ingress ─────────────────────────────────────────────────
kubectl port-forward svc/todo-api-svc 8080:80 -n todo-lab

# ── Nettoyage complet ────────────────────────────────────────────────────────
kubectl delete namespace todo-lab
minikube stop
minikube delete    # supprime la VM entière
```

---

## Structure du projet

```
k8s-todo-lab/
├── app/
│   ├── main.py              ← FastAPI app (CRUD todos + healthchecks)
│   └── requirements.txt
├── Dockerfile               ← multi-stage build (builder + image finale)
├── k8s/
│   ├── base/
│   │   ├── 00-namespace.yaml
│   │   ├── 01-configmap.yaml   ← ConfigMap + Secret
│   │   ├── 02-deployment.yaml  ← Deployment avec probes + resources
│   │   └── 03-service.yaml     ← Service NodePort
│   ├── postgres/
│   │   └── postgres.yaml       ← PVC + Deployment + Service ClusterIP
│   ├── ingress/
│   │   └── ingress.yaml        ← Ingress nginx
│   └── helm/
│       └── todo-app/           ← Chart Helm (bonus)
│           ├── Chart.yaml
│           ├── values.yaml
│           └── templates/
│               └── deployment.yaml
└── .github/
    └── workflows/
        └── ci.yaml             ← GitHub Actions : build + push ghcr.io
```

---

## Concepts couverts

| Concept K8s | Étape |
|-------------|-------|
| Namespace | 2 |
| Pod | 2 |
| Deployment + ReplicaSet | 2 |
| Service (NodePort, ClusterIP) | 2, 3 |
| ConfigMap + Secret | 2 |
| Liveness/Readiness probes | 2 |
| PersistentVolumeClaim | 3 |
| DNS interne (`svc.namespace`) | 3 |
| Scaling horizontal | 4 |
| RollingUpdate + Rollback | 4 |
| Ingress | 5 |
| Helm | 6 |
