# KubeActuary

[English](README.md) | 한국어 · [v1.0.0](CHANGELOG.md) · [다운로드](https://github.com/Rafe-Giho/KubeActuary/releases/tag/v1.0.0) · [MIT](LICENSE)

KubeActuary는 사람이나 AI가 제안한 Kubernetes 작업을 검토하는 CLI입니다.
작업의 의도, 대상, 위험도, 필수 증거, 롤백 계획을 **OperationCapsule**이라는
JSON 파일 하나에 기록합니다. 어떤 증거가 누락되거나 실패했는지, 만료됐거나
다른 작업에 연결됐는지 확인할 수 있습니다.

게이트가 열리면 제출한 기록이 검사 조건을 충족했다는 뜻입니다.
**KubeActuary는 제안된 작업을 실행하지 않습니다.** 실제 반영은 조직의 인증,
RBAC, 배포 정책에 따라 별도 절차로 진행합니다.

## 오프라인으로 시작하기

루트 디렉터리에서 Python 3.11 이상으로 실행하세요. 표준 라이브러리만 사용하며
아래 예제에는 클러스터, 자격 증명, 모델, 상주 서버가 필요 없습니다.

```sh
python3 -B bin/kube-actuary --version
python3 -B bin/kube-actuary verify examples/read-pods.verified.capsule.json
python3 -B bin/kube-actuary gate examples/apply-configmap.preflight.capsule.json \
  --manifest examples/configmap-demo.yaml \
  --rollback-manifest examples/configmap-demo.rollback.yaml --format json
python3 -B bin/kube-actuary inspect examples/scale-prod-deployment.capsule.json
```

조회와 ConfigMap 예제는 통과합니다. 운영 환경의 복제본 수 변경 예제에는
필수 증거가 빠져 있습니다. 모두 모의 데이터이므로 실제 승인 자료로 사용하지 마세요.
배포판의 디렉터리 구조를 유지하고 `bin`을 `PATH`에 추가하면 `kubectl actuary`로도 실행할 수 있습니다.

## 새 변경 검토하기

```sh
python3 -B bin/kube-actuary draft --actor ai-agent --context demo \
  --intent "prepare the demo configuration" \
  --manifest examples/configmap-demo.yaml --out review.json
python3 -B bin/kube-actuary validate review.json
python3 -B bin/kube-actuary inspect review.json
python3 -B bin/kube-actuary gate review.json --format json
```

마지막 명령은 증거가 없는 초안이므로 종료 코드 1을 반환합니다.
[증거 수집 안내](docs/collectors.md)에 따라 의도와 대상 검토, 권한, 서버 측
모의 적용, 차이 확인, 롤백 계획, 사후 점검 계획을 기록합니다.
변경에는 컨텍스트를, 네임스페이스 범위 작업에는 네임스페이스를 명시합니다.
단일 JSON 객체 또는 지원하는 형식의 YAML을 사용하세요.

- `validate`는 구조를 확인합니다. `verify`와 `gate`는 동일한 판정을 다시 계산합니다.
  종료 코드 0은 통과, 1은 차단 또는 오류, 2는 잘못된 명령 인수입니다.
- `--format json`으로 [버전이 있는 판정 결과](schemas/decision.v1.schema.json)를 받습니다.
  `executionAllowed`는 항상 `false`입니다.
- 인계 직전에 두 파일을 다시 대조하고 `--max-evidence-age`로 유효 시간을 초 단위로 지정하세요.
  보호된 검토 기록에서 얻은 `--expect-receipt` 값을 사용합니다.
  해시와 작성자 이름만으로 신원을 증명할 수 없습니다. [CI 예제](examples/agent-local-ci.runbook.md)
- 권한 확인, 모의 적용, 차이 수집, `compatibility --run`은 Kubernetes API와 통신합니다.
  로컬 인증 플러그인이 실행될 수 있으므로 신뢰할 수 있는 kubectl과 kubeconfig를 사용하세요.
  [위협 모델](docs/threat-model.md)

## 연동 안내

| 목적 | 문서 |
| --- | --- |
| AI 도구에 검토 기능 제공 | [MCP 표준 입출력](docs/mcp.md), [에이전트 작업 절차](examples/agent-codex-workflow.runbook.md) |
| 외부 정책 결과 요구 | [OPA, Kyverno, kube-linter, kube-score, Pluto](docs/policy-adapters.md) |
| GitOps에서 변경 검토 | [연동 방식](docs/interoperability.md) |
| 지정한 컨텍스트의 점검 계획 확인 | [호환성 검사](docs/kubernetes-compatibility.md#checking-a-context) |
| 클러스터에 검토 기록 보관 | [CRD](docs/crd-design.md), [선택형 컨트롤러](docs/controller.md), [Helm](docs/helm-smoke.md), [Kustomize](docs/kustomize.md) |
| API 요청 검토 | [감사 정책과 로컬 시뮬레이터](docs/admission.md) |

## v1.0.0 범위

로컬 CLI, 판정 형식, 이식 가능한 배포판이 이번 안정 버전의 범위입니다.
캡슐과 CRD의 API 이름에는 기존 알파 버전을 유지했습니다.
이전 버전에서 작업 해시 없이 수집한 증거는 [이전 안내](docs/api-freeze.md)에 따라 다시 수집해야 합니다.
선택형 클러스터 기능의 [검증 범위와 한계](docs/completion-audit.md)를 확인하세요.

소스 체크아웃에서 다음 명령을 실행합니다. `dist` 아래의 새 디렉터리에 번들을 만들며
외부에 게시하지 않습니다.

```sh
python3 -B -m unittest discover -s tests
python3 -B -m kubeactuary.release
python3 -B -m kubeactuary.release --check
```

[프로젝트 재평가](docs/project-assessment.md) · [개발 계획](docs/roadmap.md) ·
[호환성](docs/kubernetes-compatibility.md) · [설치](docs/release-archives.md) ·
[보안](SECURITY.md) · [기여](CONTRIBUTING.md)
