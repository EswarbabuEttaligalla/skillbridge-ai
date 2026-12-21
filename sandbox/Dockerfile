# Dedicated sandbox image for student code execution (SANDBOX_MODE=container).
# Run with: docker run --rm --network none --read-only --memory 256m \
#   --cpus 0.5 --pids-limit 64 skillbridge-sandbox
# The API should dispatch evaluations to a pool of these containers instead
# of executing in-process namespaces when deployed at scale.
FROM python:3.12-slim
RUN useradd --create-home --uid 10001 sandbox
USER sandbox
WORKDIR /tmp
ENTRYPOINT ["python", "-I", "-c"]
