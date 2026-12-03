FROM apache/beam_python3.11_sdk:2.61.0

COPY --from=gcr.io/dataflow-templates-base/python311-template-launcher-base:latest \
    /opt/google/dataflow/python_template_launcher \
    /opt/google/dataflow/python_template_launcher

ENV PYTHONPATH="/template"
ENV FLEX_TEMPLATE_PYTHON_REQUIREMENTS_FILE="/template/requirements.txt"
ENV FLEX_TEMPLATE_PYTHON_PY_FILE="/template/src/main.py"

WORKDIR /template

COPY requirements.txt .
COPY src/ ./src/
COPY src/ /usr/local/lib/python3.11/site-packages/src/

RUN pip install --no-cache-dir -r $FLEX_TEMPLATE_PYTHON_REQUIREMENTS_FILE

ENTRYPOINT ["/opt/apache/beam/boot"]
