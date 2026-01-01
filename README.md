# TP 26 : Microservice observable & résilient avec MySQL + Actuator + Profiles + Wait Strategy + Resilience4j + Multi-instances

<img width="959" height="457" alt="image" src="https://github.com/user-attachments/assets/4a7452d9-ac16-45f4-aad4-1c18ca56b9c9" />
<img width="953" height="452" alt="image" src="https://github.com/user-attachments/assets/2757770c-9b04-42ca-a869-910480b9c1fd" />


## Vue d'ensemble

Ce projet démontre la construction de 2 microservices résilients et observables :

### 1. **pricing-service**
Un service qui renvoie un prix. Il peut simuler des pannes volontairement pour tester la robustesse.

### 2. **book-service**  
Un service qui gère des livres (titre, auteur, stock) dans une base MySQL.

Quand on emprunte un livre, book-service :
- Décrémente le stock en base
- Appelle pricing-service pour récupérer un prix
- Si pricing-service est en panne, book-service continue avec un fallback (prix = 0.0)

## Architecture finale

```
┌─────────────────────────────────────────────────────┐
│                  Docker Compose                      │
├──────────────┬──────────────┬────────────────────────┤
│   MySQL      │  pricing-    │  book-service          │
│   :3306      │  service     │  (3 instances)         │
│              │  :8082       │  :8081, :8083, :8084   │
└──────────────┴──────────────┴────────────────────────┘
```

**Services déployés :**
- `mysql` (port 3306) avec volume persistant
- `pricing-service` (port 8082)
- `book-service-1` (port 8081)
- `book-service-2` (port 8083)
- `book-service-3` (port 8084)

## Ce que vous apprenez

✅ **Actuator** : vérifier si un service est vivant et prêt  
✅ **Healthcheck Docker** : comment Docker sait qu'un service est OK  
✅ **Profiles Spring** : changer la config selon l'environnement (dev vs docker)  
✅ **MySQL volume** : garder les données après redémarrage  
✅ **Wait strategy** : attendre MySQL avant de démarrer l'app  
✅ **Résilience** : retry + circuit breaker + fallback (Resilience4j)  
✅ **Multi-instances** : pourquoi `synchronized` ne marche plus et comment utiliser un verrou DB  

## Prérequis

- **JDK 17 ou 21**
- **Maven 3.9+**
- **Docker + Docker Compose** (v2 conseillé)

## Structure du projet

```
lab-observable-resilient/
├── book-service/
│   ├── src/main/java/com/example/bookservice/
│   │   ├── BookServiceApplication.java
│   │   ├── config/HttpConfig.java
│   │   ├── domain/Book.java
│   │   ├── repo/BookRepository.java
│   │   ├── service/
│   │   │   ├── BookService.java
│   │   │   └── PricingClient.java
│   │   └── web/
│   │       ├── ApiErrors.java
│   │       ├── BookController.java
│   │       └── InstanceController.java
│   ├── src/main/resources/
│   │   ├── application.yml
│   │   ├── application-dev.yml
│   │   └── application-docker.yml
│   ├── Dockerfile
│   └── pom.xml
├── pricing-service/
│   ├── src/main/java/com/example/pricingservice/
│   │   ├── PricingServiceApplication.java
│   │   └── web/PricingController.java
│   ├── src/main/resources/application.yml
│   ├── Dockerfile
│   └── pom.xml
├── docker-compose.yml
└── README.md
```

## Guide de démarrage

### Option 1 : Test local (sans Docker)

#### 1. Démarrer pricing-service

```powershell
cd pricing-service
mvn spring-boot:run
```

#### 2. Démarrer book-service en mode dev (H2)

```powershell
cd book-service
$env:SPRING_PROFILES_ACTIVE="dev"; mvn spring-boot:run
```

**Checkpoints :**
- Health: `http://localhost:8081/actuator/health`
- Créer un livre:
```powershell
curl -X POST http://localhost:8081/api/books `
  -H "Content-Type: application/json" `
  -d '{"title":"Dune","author":"Herbert","stock":2}'
```
- Emprunter:
```powershell
curl -X POST http://localhost:8081/api/books/1/borrow
```

### Option 2 : Déploiement Docker Compose (recommandé)

#### 1. Construire et démarrer tous les services

```powershell
docker compose up -d --build
```

Cette commande :
- Construit les images Docker
- Démarre MySQL avec healthcheck
- Démarre pricing-service
- Démarre 3 instances de book-service (attend MySQL et pricing)

#### 2. Vérifier l'état des services

```powershell
# Vérifier tous les conteneurs
docker compose ps

# Healthcheck pricing-service
curl http://localhost:8082/actuator/health

# Healthcheck book-service instances
curl http://localhost:8081/actuator/health
curl http://localhost:8083/actuator/health
curl http://localhost:8084/actuator/health
```

#### 3. Vérifier les multi-instances

```powershell
curl http://localhost:8081/api/debug/instance
curl http://localhost:8083/api/debug/instance
curl http://localhost:8084/api/debug/instance
```

Vous devriez voir 3 hostnames différents (ex: `book-service-1`, `book-service-2`, `book-service-3`).

## Scénarios de validation

### 🧪 Scénario 1 : Données partagées (même MySQL)

Créer un livre via instance 1 :
```powershell
curl -X POST http://localhost:8081/api/books `
  -H "Content-Type: application/json" `
  -d '{"title":"Dune","author":"Herbert","stock":3}'
```

Lire via instances 2 et 3 :
```powershell
curl http://localhost:8083/api/books
curl http://localhost:8084/api/books
```

**Attendu :** Même liste sur toutes les instances (DB commune).

---

### 🧪 Scénario 2 : Stock cohérent (verrou DB)

Emprunter plusieurs fois en répartissant sur les instances :
```powershell
curl -X POST http://localhost:8081/api/books/1/borrow
curl -X POST http://localhost:8083/api/books/1/borrow
curl -X POST http://localhost:8084/api/books/1/borrow
curl -X POST http://localhost:8083/api/books/1/borrow
```

**Attendu :**
- 3 succès (stock 3 → 0)
- 4ème appel : HTTP 409 + `{"error":"Plus d'exemplaires"}`

**Explication :** Le verrou DB (`PESSIMISTIC_WRITE`) empêche les accès concurrents.

---

### 🧪 Scénario 3 : Résilience - pricing down (fallback)

Arrêter pricing-service :
```powershell
docker compose stop pricing-service
```

Emprunter un livre :
```powershell
curl -X POST http://localhost:8081/api/books/1/borrow
```

**Attendu :** Réponse OK avec `price=0.0` (fallback activé).

Relancer pricing-service :
```powershell
docker compose start pricing-service
```

---

### 🧪 Scénario 4 : Volume MySQL - persistance

Arrêter tout :
```powershell
docker compose down
```

Redémarrer :
```powershell
docker compose up -d
```

Vérifier les livres :
```powershell
curl http://localhost:8081/api/books
```

**Attendu :** Les livres existent encore (volume persistant).

---

## API Reference

### pricing-service (port 8082)

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/prices/{bookId}` | GET | Récupère le prix d'un livre |
| `/api/prices/{bookId}?fail=true` | GET | Force une panne (test) |
| `/actuator/health` | GET | Healthcheck |

### book-service (ports 8081, 8083, 8084)

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/books` | GET | Liste tous les livres |
| `/api/books` | POST | Créer un nouveau livre |
| `/api/books/{id}/borrow` | POST | Emprunter un livre |
| `/api/debug/instance` | GET | Affiche l'instance courante |
| `/actuator/health` | GET | Healthcheck |
| `/actuator/health/readiness` | GET | Readiness probe |
| `/actuator/health/liveness` | GET | Liveness probe |

## Configuration des profils

### Profil `dev` (H2 en mémoire)
- Base de données : H2 (en mémoire)
- Pricing URL : `http://localhost:8082`
- Activation : `SPRING_PROFILES_ACTIVE=dev`

### Profil `docker` (MySQL)
- Base de données : MySQL (conteneur)
- Pricing URL : `http://pricing-service:8082`
- DNS automatique entre conteneurs
- Activation : automatique dans Docker (défini dans Dockerfile)

## Resilience4j Configuration

### Retry
- **Max tentatives** : 3
- **Délai** : 300ms entre chaque tentative

### Circuit Breaker
- **Type** : COUNT_BASED
- **Fenêtre** : 10 appels
- **Seuil d'échec** : 50%
- **Durée ouvert** : 10s
- **Appels en half-open** : 2

## Commandes utiles

```powershell
# Voir les logs d'un service
docker compose logs -f book-service-1
docker compose logs -f pricing-service
docker compose logs -f mysql

# Redémarrer un service
docker compose restart book-service-1

# Arrêter tout
docker compose down

# Arrêter et supprimer volumes
docker compose down -v

# Rebuild sans cache
docker compose build --no-cache
```

## Remarques pédagogiques importantes

### ⚠️ Erreur N°1 : localhost dans Docker
**Problème :** Utiliser `localhost:3306` dans `application-docker.yml`  
**Cause :** `localhost` dans un conteneur = le conteneur lui-même, pas la machine hôte  
**Solution :** Utiliser le nom du service : `mysql:3306`

### ⚠️ Erreur N°2 : Fallback non appelé
**Problème :** Le fallback Resilience4j ne s'active pas  
**Cause :** Signature incorrecte de la méthode fallback  
**Solution :** La méthode fallback doit avoir les **mêmes paramètres + `Throwable`**

### ⚠️ Erreur N°3 : Démarrage trop tôt
**Problème :** book-service démarre avant que MySQL soit prêt  
**Cause :** Pas de wait strategy  
**Solution :** Utiliser `depends_on` avec `condition: service_healthy`

### 💡 Verrou DB vs synchronized
En **multi-instances** (3 JVM différentes), `synchronized` ne protège que dans une seule JVM.  
**Solution :** Utiliser un verrou base de données (`@Lock(PESSIMISTIC_WRITE)`)

### 💡 Actuator en production
- En production, limiter l'exposition : `include: "health"`
- Activer les probes pour Kubernetes : `probes.enabled: true`
- Sécuriser avec Spring Security si nécessaire

## Troubleshooting

### MySQL connection refused
```
Caused by: java.net.ConnectException: Connection refused
```
**Solution :** Vérifier que MySQL est healthy : `docker compose ps`

### Healthcheck failing
```
Health check failed
```
**Solution :** Vérifier que `curl` est installé dans l'image Docker

### Port already in use
```
Bind for 0.0.0.0:8081 failed: port is already allocated
```
**Solution :** Arrêter les processus sur ce port ou changer le port dans `docker-compose.yml`

---

## Auteur
**TP 26** - Architecture des composants d'entreprise

## Licence
Ce projet est à usage pédagogique.
