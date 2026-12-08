# Task Management System – Microservices

Microservice version of the [Task Management System](https://github.com/boza97/task-management-system), created by decomposing the monolithic Spring Boot application. It was developed for the master's thesis *Analysis of the Impact of Dapr Technology on the Quality Attributes of Microservice Architecture in a Kubernetes Environment* (FON, University of Belgrade).

The same services run in two variants:

- **without Dapr**: REST calls with Spring `RestClient` and Resilience4j, events through Apache Kafka with Spring for Apache Kafka
- **with Dapr** (Spring profile `dapr`): service invocation, pub/sub and resiliency policies through Dapr 1.18 sidecars

## Services

| Service | Responsibility |
|---|---|
| `api-gateway` | Single entry point, routes requests to services (Spring Cloud Gateway) |
| `user-service` | Users, roles, authentication and JWT |
| `project-service` | Projects and project members |
| `task-service` | Tasks, statuses and comments, publishes task events |
| `notification-service` | Notifications created from task events |
| `audit-service` | Change history created from task events |

Each service has its own PostgreSQL database, with the schema managed by Liquibase.

## Technologies

Java 21, Spring Boot 4, Spring Cloud Gateway, Spring Data JPA, PostgreSQL 16, Liquibase, Apache Kafka, Resilience4j, Dapr 1.18, Docker, Kubernetes.

## Running with Docker Compose

```bash
docker compose up -d --build
```

This starts the databases, Kafka and all services without Dapr. The API gateway is available at `http://localhost:8080`, so the Angular frontend from the monolith repository can be used without changes.

## Running in Kubernetes

The thesis measurements ran in the local Kubernetes cluster of Docker Desktop. Images are pushed to a local registry at `localhost:5000`.

```bash
docker compose build
docker compose push

kubectl apply -f k8s/base/            # namespace, databases, Kafka

kubectl apply -f k8s/plain/apps.yaml  # variant without Dapr
# or
dapr init -k --runtime-version 1.18.2
kubectl apply -f k8s/dapr/components.yaml
kubectl apply -f k8s/dapr/apps.yaml   # variant with Dapr
```

Both variants use the same deployment names, so only one of them runs at a time.

## Message broker replacement

The `feat/rabbitmq` branch contains the replacement of Apache Kafka with RabbitMQ in both variants, used in the thesis to compare the scope of changes.

## Experiment

The `experiment/` folder contains the k6 load scripts, Chaos Mesh manifests, Python scripts that run the scenarios and process the results, and the measured results used in the thesis.

## Use of AI tools

Claude (Anthropic) helped with writing the scripts in the `experiment/` folder that automate running the scenarios and processing the results.

## License

Copyright © 2026 Božidar Mastilović
