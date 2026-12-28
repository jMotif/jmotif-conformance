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
require_cmd javac
require_cmd unzip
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
  if [[ -d "${dir}/.git" && "${dir}" != "${CHECKOUTS}/"* ]]; then
    log "using existing checkout ${dir} as is (not applying ${ref})"
    return
  fi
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
  # A pinned commit SHA that the clone already has needs no fetch, so a re-bootstrap
  # works offline. Branches and tags can move upstream and are always fetched.
  if [[ "${ref}" =~ ^[0-9a-f]{40}$ ]] && git -C "${dir}" cat-file -e "${ref}^{commit}" 2>/dev/null; then
    log "${ref} already present in ${dir}; not fetching"
  else
    # --force on fetch: a moved tag upstream (e.g. a re-cut release tag) must win
    # over a stale local one, or the pin checkout fails.
    git -C "${dir}" fetch --quiet --force --tags origin
  fi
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

# Every Maven build uses its own local repository, never ~/.m2. `mvn install` of a
# pinned checkout publishes it under whatever version its pom declares, and in
# ~/.m2 that shadows the released artifact of the same version for every later
# build on the machine: jmotif-sax master, still declaring 2.0.2, was installed
# over the real 2.0.2 that way.
MVN_REPO="${ROOT}/.build/m2"
mvn_() { mvn -Dmaven.repo.local="${MVN_REPO}" "$@"; }

# The jar a build produced, named from the pom's finalName (artifactId-version), not
# from a glob: target/ is never cleaned, so after a version bump it still holds the
# previous release's jar, and a glob can pick that one.
MVN_HELP="org.apache.maven.plugins:maven-help-plugin:3.6.0"
final_name() {
  mvn_ -q -f "$1/pom.xml" "${MVN_HELP}:evaluate" -Dexpression=project.build.finalName -DforceStdout
}
built_jar() {
  local name jar
  # Maven writes its errors to stdout, which the substitution captures; show them.
  if ! name="$(final_name "$1")"; then
    echo "cannot read the jar name of $1: mvn help:evaluate failed:" >&2
    echo "${name}" >&2
    exit 1
  fi
  jar="$1/target/${name}$2.jar"
  if [[ ! -f "${jar}" ]]; then
    echo "expected jar not found after the build: ${jar}" >&2
    exit 1
  fi
  echo "${jar}"
}

# jmotif-sax version bundled in a fat jar (empty if none or unknown).
bundled_sax_version() {
  unzip -p "$1" META-INF/maven/net.seninp/jmotif-sax/pom.properties 2>/dev/null |
    sed -n 's/^version=//p' || true
}

# .build/m2 outlives a bootstrap, and CI restores it from a cache. A jmotif-sax or jmotif-gi
# that an earlier pin installed there would stand in for the Central release of the same
# version when another project's pom declares it, so both are deleted before any build. When
# a pom declares a version other than the pinned one, that release is downloaded from Central
# again on every bootstrap, so a re-bootstrap no longer works offline.
rm -rf "${MVN_REPO}/net/seninp/jmotif-sax" "${MVN_REPO}/net/seninp/jmotif-gi"

log "building jmotif-sax (install to ${MVN_REPO} for jmotif-gi and grammarviz2)"
mvn_ -q -f "${JMOTIF_JAVA_DIR}/pom.xml" install -P single -DskipTests
JAVA_JAR="$(built_jar "${JMOTIF_JAVA_DIR}" -jar-with-dependencies)"
SAX_JAR="$(built_jar "${JMOTIF_JAVA_DIR}" "")"
SAX_VERSION="$(basename "${SAX_JAR}" .jar | sed -E 's/^jmotif-sax-//')"

log "building jmotif-gi (install to ${MVN_REPO} for grammarviz2)"
mvn_ -q -f "${JMOTIF_GI_DIR}/pom.xml" install -DskipTests
GI_JAR="$(built_jar "${JMOTIF_GI_DIR}" "")"
GI_CP="$(mvn_ -q -f "${JMOTIF_GI_DIR}/pom.xml" -Dmdep.outputFile=/dev/stdout dependency:build-classpath)"
# jmotif-gi resolves the jmotif-sax its pom declares, which can be a Central
# release rather than the pinned checkout. The Java driver tests the pinned
# jmotif-sax, so that classpath entry is replaced by the pinned jar.
GI_SAX_JAR="$(tr ':' '\n' <<<"${GI_CP}" | grep '/net/seninp/jmotif-sax/' || true)"
GI_CP="$(tr ':' '\n' <<<"${GI_CP}" | { grep -v '/net/seninp/jmotif-sax/' || true; } | paste -sd: -)"

log "building sax-vsm"
mvn_ -q -f "${SAX_VSM_DIR}/pom.xml" package -P single -DskipTests
SAX_VSM_JAR="$(built_jar "${SAX_VSM_DIR}" -jar-with-dependencies)"

log "building grammarviz2 (RRA)"
mvn_ -q -f "${GRAMMARVIZ_DIR}/pom.xml" package -P single -DskipTests
GRAMMARVIZ_JAR="$(built_jar "${GRAMMARVIZ_DIR}" -jar-with-dependencies)"

# Which jmotif-sax each Java consumer runs. A fat jar bundles the version its pom
# declares: the pinned build when that matches the pinned version, otherwise the
# Central release of that version.
sax_source() { [[ "$1" == "${SAX_VERSION}" ]] && echo "pinned build" || echo "Central release, not the pinned code"; }
GV_SAX="$(bundled_sax_version "${GRAMMARVIZ_JAR}")"
VSM_SAX="$(bundled_sax_version "${SAX_VSM_JAR}")"
log "jmotif-sax pinned: ${SAX_VERSION}"
log "  Java driver (jmotif-gi declares $(basename "${GI_SAX_JAR:-none}" .jar)): pinned jar"
log "  grammarviz2 bundles ${GV_SAX:-unknown} ($(sax_source "${GV_SAX}"))"
log "  sax-vsm bundles ${VSM_SAX:-unknown} ($(sax_source "${VSM_SAX}"))"

# A failed driver compile shows javac's errors (stderr is never discarded) and stops bootstrap.
compile_driver() {
  javac -cp "$1" -d "${ROOT}/drivers/java" "$2" || {
    echo "javac failed on $2" >&2
    exit 1
  }
}

log "compiling Java conformance driver"
mkdir -p "${ROOT}/drivers/java"
compile_driver "${SAX_JAR}:${GI_JAR}:${GI_CP}" "${ROOT}/drivers/java/ConformanceRunner.java"
JAVA_CLASSPATH="${SAX_JAR}:${GI_JAR}:${GI_CP}:${ROOT}/drivers/java"

log "compiling SAX-VSM conformance driver"
compile_driver "${SAX_VSM_JAR}" "${ROOT}/drivers/java/SaxVSMConformanceRunner.java"
JAVA_SAXVSM_CLASSPATH="${SAX_VSM_JAR}:${ROOT}/drivers/java"

log "compiling RRA conformance driver"
compile_driver "${GRAMMARVIZ_JAR}" "${ROOT}/drivers/java/RRAConformanceRunner.java"
JAVA_RRA_CLASSPATH="${GRAMMARVIZ_JAR}:${ROOT}/drivers/java"

log "compiling RRA vs HOT-SAX benchmark driver"
compile_driver "${GRAMMARVIZ_JAR}" "${ROOT}/drivers/java/RRAvsHotsaxBench.java"
JAVA_BENCH_CLASSPATH="${GRAMMARVIZ_JAR}:${ROOT}/drivers/java"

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
