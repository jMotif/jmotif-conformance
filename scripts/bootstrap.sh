#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT}/scripts/.env.local"
PIN_FILE="${ROOT}/scripts/pin_versions.env"

# shellcheck disable=SC1090
source "${PIN_FILE}"

# Pinned refs are checked out into dedicated clones under .build/checkouts/ so
# bootstrap never touches sibling working repos (it used to detach their HEADs
# at the pins and fail on uncommitted work). When a sibling working repo exists
# it seeds the initial clone (fast, local); the pinned ref is then fetched from
# GitHub. Export <NAME>_DIR (or set it in scripts/pin_versions.env) to override
# a checkout location — e.g. to point at a working repo on purpose.
CHECKOUTS="${ROOT}/.build/checkouts"

sibling_seed() {
  for candidate in "$@"; do
    if [[ -d "${candidate}/.git" ]]; then
      echo "${candidate}"
      return
    fi
  done
}

: "${JMOTIF_JAVA_DIR:=${CHECKOUTS}/jmotif-java}"
: "${JMOTIF_GI_DIR:=${CHECKOUTS}/GI}"
: "${SAX_VSM_DIR:=${CHECKOUTS}/sax-vsm_classic}"
: "${GRAMMARVIZ_DIR:=${CHECKOUTS}/grammarviz2_src}"
: "${JMOTIF_R_DIR:=${CHECKOUTS}/jmotif-R}"
: "${SAXPY_DIR:=${CHECKOUTS}/saxpy}"

log() { printf '==> %s\n' "$*"; }

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "missing required command: $1" >&2
    exit 1
  }
}

log "checking prerequisites"
require_cmd git
require_cmd mvn
require_cmd java
require_cmd R
require_cmd Rscript
if command -v uv >/dev/null 2>&1; then
  PYTHON_BOOTSTRAP="uv"
else
  PYTHON_BOOTSTRAP="venv"
  require_cmd python3
fi

maybe_clone() {
  local url="$1"
  local dir="$2"
  local ref="$3"
  shift 3    # remaining args: sibling working repos usable as a local clone seed
  if [[ ! -d "${dir}/.git" ]]; then
    local seed
    seed="$(sibling_seed "$@")"
    if [[ -n "${seed}" ]]; then
      log "cloning ${dir} from local ${seed}"
      git clone --quiet "${seed}" "${dir}"
      git -C "${dir}" remote set-url origin "${url}"
    else
      log "cloning ${url} into ${dir}"
      git clone --quiet "${url}" "${dir}"
    fi
  fi
  log "checking out ${ref} in ${dir}"
  # --force on fetch: a moved tag upstream (e.g. a re-cut release tag) must win
  # over a stale local one, or the pin checkout fails.
  git -C "${dir}" fetch --quiet --force --tags origin
  git -C "${dir}" checkout --quiet "${ref}"
  # Only fast-forward when tracking a branch; a pinned SHA leaves a detached
  # HEAD (rev-parse --abbrev-ref == "HEAD") and pulling would defeat the pin.
  local branch
  branch="$(git -C "${dir}" rev-parse --abbrev-ref HEAD)"
  if [[ "${branch}" != "HEAD" ]]; then
    git -C "${dir}" pull --ff-only origin "${branch}" || true
  fi
}

mkdir -p "${CHECKOUTS}"
maybe_clone "https://github.com/jMotif/SAX.git" "${JMOTIF_JAVA_DIR}" "${JMOTIF_JAVA_REF:-master}" \
  "${ROOT}/../SAX" "${ROOT}/../jmotif-java"
maybe_clone "https://github.com/jMotif/GI.git" "${JMOTIF_GI_DIR}" "${JMOTIF_GI_REF:-master}" \
  "${ROOT}/../GI" "${ROOT}/../jmotif-gi"
maybe_clone "https://github.com/jMotif/sax-vsm_classic.git" "${SAX_VSM_DIR}" "${SAX_VSM_REF:-master}" \
  "${ROOT}/../sax-vsm_classic" "${ROOT}/../sax-vsm"
maybe_clone "https://github.com/GrammarViz2/grammarviz2_src.git" "${GRAMMARVIZ_DIR}" "${GRAMMARVIZ_REF:-master}" \
  "${ROOT}/../grammarviz2_src" "${ROOT}/../grammarviz2"
maybe_clone "https://github.com/jMotif/jmotif-R.git" "${JMOTIF_R_DIR}" "${JMOTIF_R_REF:-master}" \
  "${ROOT}/../jmotif-R"
maybe_clone "https://github.com/seninp/saxpy.git" "${SAXPY_DIR}" "${SAXPY_REF:-master}" \
  "${ROOT}/../saxpy"

log "building jmotif-sax (install to local repo for jmotif-gi)"
mvn -q -f "${JMOTIF_JAVA_DIR}/pom.xml" install -P single -DskipTests
JAVA_JAR="${JMOTIF_JAVA_DIR}/target/jmotif-sax-"*"-jar-with-dependencies.jar"
JAVA_JAR="$(ls -1 ${JAVA_JAR} | tail -n 1)"

log "building jmotif-gi (install to local repo for grammarviz2)"
mvn -q -f "${JMOTIF_GI_DIR}/pom.xml" install -DskipTests
GI_JAR="${JMOTIF_GI_DIR}/target/jmotif-gi-"*".jar"
GI_JAR="$(ls -1 ${GI_JAR} | grep -v 'sources\\|javadoc' | head -n 1)"
GI_CP="$(mvn -q -f "${JMOTIF_GI_DIR}/pom.xml" -Dmdep.outputFile=/dev/stdout dependency:build-classpath)"

log "building sax-vsm"
mvn -q -f "${SAX_VSM_DIR}/pom.xml" package -P single -DskipTests
SAX_VSM_JAR="${SAX_VSM_DIR}/target/sax-vsm-"*"-jar-with-dependencies.jar"
SAX_VSM_JAR="$(ls -1 ${SAX_VSM_JAR} | tail -n 1)"

log "building grammarviz2 (RRA)"
mvn -q -f "${GRAMMARVIZ_DIR}/pom.xml" package -P single -DskipTests
GRAMMARVIZ_JAR="${GRAMMARVIZ_DIR}/target/grammarviz2-"*"-jar-with-dependencies.jar"
GRAMMARVIZ_JAR="$(ls -1 ${GRAMMARVIZ_JAR} | tail -n 1)"

log "compiling Java conformance driver"
mkdir -p "${ROOT}/drivers/java"
javac -cp "${GI_JAR}:${GI_CP}" -d "${ROOT}/drivers/java" "${ROOT}/drivers/java/ConformanceRunner.java"
JAVA_CLASSPATH="${GI_JAR}:${GI_CP}:${ROOT}/drivers/java"

log "compiling SAX-VSM conformance driver"
javac -cp "${SAX_VSM_JAR}" -d "${ROOT}/drivers/java" "${ROOT}/drivers/java/SaxVSMConformanceRunner.java"
JAVA_SAXVSM_CLASSPATH="${SAX_VSM_JAR}:${ROOT}/drivers/java"

log "compiling RRA conformance driver"
javac -cp "${GRAMMARVIZ_JAR}" -d "${ROOT}/drivers/java" "${ROOT}/drivers/java/RRAConformanceRunner.java"
JAVA_RRA_CLASSPATH="${GRAMMARVIZ_JAR}:${ROOT}/drivers/java"

log "compiling RRA vs HOT-SAX benchmark driver (optional; needs GrammarViz with RRAIntervalBuilder)"
JAVA_BENCH_CLASSPATH=""
if javac -cp "${GRAMMARVIZ_JAR}" -d "${ROOT}/drivers/java" "${ROOT}/drivers/java/RRAvsHotsaxBench.java" 2>/dev/null; then
  JAVA_BENCH_CLASSPATH="${GRAMMARVIZ_JAR}:${ROOT}/drivers/java"
else
  log "skipped RRAvsHotsaxBench compile at pinned GrammarViz ref — run ./scripts/bench_rra_hotsax.sh to compile against a newer checkout"
fi

log "installing jmotif-R"
R_LIBS_USER="${ROOT}/.build/r-library"
mkdir -p "${R_LIBS_USER}"
export R_LIBS_USER
log "installing R dependencies into ${R_LIBS_USER}"
Rscript -e '
lib <- Sys.getenv("R_LIBS_USER")
dir.create(lib, showWarnings = FALSE, recursive = TRUE)
pkgs <- c("Rcpp", "jsonlite")
need <- pkgs[!vapply(pkgs, function(p) requireNamespace(p, quietly = TRUE, lib.loc = lib), logical(1))]
if (length(need)) install.packages(need, lib = lib, repos = "https://cloud.r-project.org")
'
R CMD INSTALL -l "${R_LIBS_USER}" "${JMOTIF_R_DIR}"

log "installing saxpy"
# Both paths install into the same explicit venv under .build/ — never into a
# venv that happens to live in the saxpy checkout (fresh .build/checkouts
# clones have none).
PYTHON_VENV="${ROOT}/.build/python-venv"
if command -v uv >/dev/null 2>&1; then
  if [[ ! -x "${PYTHON_VENV}/bin/python" ]]; then
    uv venv "${PYTHON_VENV}" >/dev/null
  fi
  uv pip install --python "${PYTHON_VENV}/bin/python" -q -e "${SAXPY_DIR}"
else
  if [[ ! -x "${PYTHON_VENV}/bin/python" ]]; then
    python3 -m venv "${PYTHON_VENV}"
  fi
  "${PYTHON_VENV}/bin/pip" install -q -e "${SAXPY_DIR}"
fi
PYTHON_BIN="${PYTHON_VENV}/bin/python"

cat >"${ENV_FILE}" <<EOF
JMOTIF_JAVA_DIR=${JMOTIF_JAVA_DIR}
JMOTIF_JAVA_JAR=${JAVA_JAR}
JMOTIF_JAVA_CLASSPATH=${JAVA_CLASSPATH}
JMOTIF_GI_DIR=${JMOTIF_GI_DIR}
JMOTIF_GI_JAR=${GI_JAR}
SAX_VSM_DIR=${SAX_VSM_DIR}
SAX_VSM_JAR=${SAX_VSM_JAR}
JAVA_SAXVSM_CLASSPATH=${JAVA_SAXVSM_CLASSPATH}
GRAMMARVIZ_DIR=${GRAMMARVIZ_DIR}
GRAMMARVIZ_JAR=${GRAMMARVIZ_JAR}
JAVA_RRA_CLASSPATH=${JAVA_RRA_CLASSPATH}
JAVA_BENCH_CLASSPATH=${JAVA_BENCH_CLASSPATH}
JMOTIF_R_DIR=${JMOTIF_R_DIR}
R_LIBS_USER=${R_LIBS_USER}
SAXPY_DIR=${SAXPY_DIR}
PYTHON_BIN=${PYTHON_BIN}
EOF

log "wrote ${ENV_FILE}"
log "bootstrap complete"
