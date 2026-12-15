$ErrorActionPreference='Stop'
$paths=@{
 'github-source/tests/test_rag_verification.py'='/in/tests/test_rag_verification.py'
 'github-source/streamlit_rag.py'='/in/streamlit_rag.py'
 'github-source/tests/security/test_museum.py'='/in/test_museum.py'
 'github-source/integration/bridge.py'='/in/src/bridge.py'
 'docker-image-source/backend/app/dashboard.py'='/in/reference/dashboard.py'
 'MuseumGuide_Docker_Bundle/fixes/main.py'='/in/reference/main.py'
 'MuseumGuide_Docker_Bundle/fixes/access.py'='/in/reference/access.py'
}
$options = @('run','--rm','--network','none','--read-only','--tmpfs','/tmp','-e','BRIDGE_MODE=web','--entrypoint','python')
foreach($key in $paths.Keys){$options+=@('--mount',"type=bind,src=$((Resolve-Path -LiteralPath $key).Path),dst=$($paths[$key]),readonly")}
docker @options museum-guide-app:local -B -m pytest -q --tb=short -p no:cacheprovider /in/tests/test_rag_verification.py /in/test_museum.py
if($LASTEXITCODE){throw 'Targeted tests failed'}
