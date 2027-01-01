# Apto 3D num contêiner: a skill em ~/.agents, CADCraft, SolidCraft, cloudflared e o servidor da página.
#   docker build -t apto-3d .
#   docker run -d --name apto3d -p 127.0.0.1:8765:8765 -v apto3d-dados:/dados apto-3d      -> http://localhost:8765
# A porta fica presa ao 127.0.0.1 de propósito: quem abre a página consegue editar o projeto.
# As fotos realistas precisam de placa de vídeo, que este contêiner não configura.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 apto && mkdir /dados && chown apto /dados
USER apto
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /home/apto/.agents/skills/apto-3d

# os programas primeiro, para mudanças na skill não baixarem tudo de novo
COPY --chown=apto scripts/ scripts/
RUN python scripts/instalar.py --baixar

COPY --chown=apto . .
RUN mkdir -p /home/apto/.claude/skills && ln -s /home/apto/.agents/skills/apto-3d /home/apto/.claude/skills/apto-3d

VOLUME /dados
EXPOSE 8765
CMD ["python", "docker/entrar.py"]
