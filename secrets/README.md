# secrets/

prod file-secret 채널. 비밀번호를 파일로 두면 docker compose 가 `/run/secrets/<name>` 으로 마운트하고,
앱(pydantic `secrets_dir=/run/secrets`)이 파일명을 필드명(postgres_password·rabbitmq_password)으로 자동 매핑한다.
컨테이너 env(docker inspect·/proc/environ)에 비밀번호가 안 뜬다.

## 생성

```bash
umask 077   # 생성 파일 권한 600
printf '%s' '강한-DB-비밀번호'  > secrets/postgres_password
printf '%s' '강한-MQ-비밀번호'  > secrets/rabbitmq_password
chmod 600 secrets/postgres_password secrets/rabbitmq_password
```

`printf` 사용(끝에 개행 없음) — `echo` 는 trailing newline 이 붙어 비밀번호 불일치를 유발할 수 있다.

## 주의

- 파일명은 정확히 `postgres_password`, `rabbitmq_password` (pydantic 필드명과 일치해야 자동 매핑).
- weak 값(빈값·password·admin·root·changeme)은 APP_ENV=prod 에서 앱이 기동 거부한다.
- 본 디렉토리의 실제 secret 파일은 절대 커밋하지 않는다 (.gitignore 로 제외).
- 호스트 디스크 평문은 남으므로 권한 600 + 디스크 암호화는 운영자 책임.
