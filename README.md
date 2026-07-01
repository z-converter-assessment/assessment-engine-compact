# assessment-engine-compact

에이전트가 메시지큐(RabbitMQ)로 발행하는 inventory/metrics/error 데이터를 순수 비동기 컨슈머로 받아
TimescaleDB에 적재한다. 적재된 데이터는 다른 애플리케이션이 TimescaleDB를 직접 조회해 사용한다.

구성(docker compose): TimescaleDB + RabbitMQ + migrate(스키마 1회 적용) + consumer.

## 요구사항

- Docker Engine + Docker Compose v2 (+ buildx)
- 최초 1회 인터넷 (이미지 pull + 빌드)

### Docker 설치 (Ubuntu)

```bash
# 1) Docker 공식 apt 저장소 등록
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# 2) Engine + Compose v2 + buildx 설치 (저장소 등록 직후 apt-get update 필수)
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# 3) sudo 없이 사용 (재로그인 또는 newgrp docker 후 적용)
sudo usermod -aG docker "$USER"

# 4) 확인
docker --version
docker compose version
```

## 사용법

```bash
# 1) 환경변수
cp env.example .env

# 2) 비밀번호 파일 (권한 600). 상세: secrets/README.md
umask 077
printf '%s' '강한-DB-비밀번호' > secrets/postgres_password
printf '%s' '강한-MQ-비밀번호' > secrets/rabbitmq_password

# 3) 빌드 + 기동 (migrate가 스키마 적용 후 consumer 기동)
docker compose up -d --build

# 상태 / 로그
docker compose ps
docker compose logs -f consumer

# 종료 (consumer는 SIGTERM으로 graceful 종료)
docker compose down
```

## 데이터 흐름

```
agent --(AMQP)--> RabbitMQ(exchange "assessment")
  server.inventory -> upsert  server_inventory
  server.metrics   -> insert  server_metrics / disk_io / net_io / mount_usage
  server.error     -> insert  server_error

other app --(SQL read)--> TimescaleDB
```

## 설정

`env.example`의 값으로 조정한다. 비밀번호는 .env가 아니라 `secrets/*` 파일로만 주입한다(file-secret).
다른 스택과 포트가 겹치면 `*_HOST_PORT`만 바꾼다(앱 내부 포트와 분리됨).
