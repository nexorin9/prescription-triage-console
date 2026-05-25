# Prescription Triage Console - Dockerfile
# Multi-stage build for Python + Node.js application

FROM python:3.10-slim as python-stage

WORKDIR /app

# Install Python dependencies
COPY src/python/requirements.txt /app/src/python/requirements.txt
RUN pip install --no-cache-dir -r /app/src/python/requirements.txt

# Copy Python source
COPY src/python/ /app/src/python/
COPY data/ /app/data/

# Expose bridge port
EXPOSE 5000

# Default command (can be overridden)
CMD ["python", "-m", "bridge", "--rules", "data/drug_safety_rules.json"]


FROM node:18-slim as node-stage

WORKDIR /app

# Install Node.js dependencies
COPY src/node/package*.json /app/src/node/
RUN cd /app/src/node && npm install --production

# Copy Node.js source
COPY src/node/ /app/src/node/

# Expose API port
EXPOSE 3000

# Default command
CMD ["node", "dist/index.js"]


# Multi-stage final image
FROM python:3.10-slim

WORKDIR /app

# Install Python dependencies
COPY --from=python-stage /usr/local/lib/python3.10/site-packages /usr/local/lib/python3.10/site-packages
COPY --from=python-stage /app/src/python /app/src/python
COPY --from=python-stage /app/data /app/data

# Install Node.js
RUN apt-get update && apt-get install -y curl && \
    curl -fsSL https://deb.nodesource.com/setup_18.x | bash - && \
    apt-get install -y nodejs && \
    rm -rf /var/lib/apt/lists/*

# Copy Node.js app
COPY --from=node-stage /app/src/node /app/src/node
RUN cd /app/src/node && npm install --production

# Create non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Expose ports
EXPOSE 3000 5000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:3000/health || exit 1

# Start both services
CMD ["sh", "-c", "python -m bridge --rules data/drug_safety_rules.json & npm start"]