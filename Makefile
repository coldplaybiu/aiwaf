# 文件路径: Makefile

.PHONY: up down logs restart build clean ollama-pull backup

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f --tail=200

restart:
	docker compose down && docker compose up -d

build:
	docker compose build --no-cache

clean:
	docker compose down -v --remove-orphans
	docker system prune -f

ollama-pull:
	docker compose --profile ai up -d ollama
	docker exec -it ollama ollama pull qwen2:7b

backup:
	docker exec -t waf-db pg_dump -U waf -d ai_waf > backup_ai_waf_$$(date +%Y%m%d_%H%M%S).sql
