#!/usr/bin/env bash
# Runs the PHPP export in a new Terminal window, waits for it, and prints what it printed.
# The Terminal is needed on MacOS because Rhino cannot get permission to control Excel.
#
# The export runs as a job script in Terminal, and the two sides share a temporary folder:
#   job.sh     what Terminal runs
#   pid        process number of the job
#   started/   made by the job when it starts, or by this script when it gives up waiting. Only one
#              of them can make it, so a job that starts too late stops before it does anything.
#   log        what the export printed
#   exit_code  written when the export ends
# If 'pid' is gone and there is no 'exit_code', the window was closed.
#
# Exits with the exit code of the export, or 1 if it did not run to its end.

exe_path=$1
python_exe_path=$2
python_script_path=$3
hbjson_file_path=$4
activate_variants=$5
clear_stale=$6

# Seconds for the Terminal window to open and its shell to start.
start_timeout=${PHX_TERMINAL_START_TIMEOUT:-60}

echo Using:
echo "- Path: ${exe_path}"
echo "- Python: ${python_exe_path}"
echo "- Script: ${python_script_path}"
echo "- HBJSON: ${hbjson_file_path}"
echo "- Variants: ${activate_variants}"
echo "- Clear stale: ${clear_stale}"

# Print an error message for 'PHX/run.py', in the format of 'PHX/_phpp_messages.py', and stop.
# The text must be plain ASCII, with no quotes or backslashes.
fail() {
    echo "PHX-MESSAGE {\"level\": \"error\", \"text\": \"$1\"}"
    exit 1
}

job_dir=$(mktemp -d "${TMPDIR:-/tmp}/phx-phpp.XXXXXX") ||
    fail "PHX could not make a temporary folder for the PHPP export. Nothing was written to the workbook."

clean_up() {
    rm -f "$job_dir/job.sh" "$job_dir/pid" "$job_dir/log" "$job_dir/exit_code" "$job_dir/exit_code.new"
    rmdir "$job_dir/started" "$job_dir" 2>/dev/null
}
trap clean_up EXIT

# -- '%q' quotes each value for the shell that reads the job, whatever characters a path has.
{
    printf 'job_dir=%q\n' "$job_dir"
    printf 'exe_path=%q\n' "$exe_path"
    printf 'command=(%q %q %q' "$python_exe_path" "$python_script_path" "$hbjson_file_path"
    [ -n "$activate_variants" ] && printf ' %q' "$activate_variants"
    [ -n "$clear_stale" ] && printf ' %q' "$clear_stale"
    printf ')\n'
    cat <<'JOB'
echo $$ >"$job_dir/pid" && mkdir "$job_dir/started" || {
    echo "Grasshopper stopped waiting for this PHPP export, so it was not started."
    exit 1
}
echo "Grasshopper is waiting for this PHPP export. To stop the export, close this window."
cd "$exe_path"
export PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8
"${command[@]}" 2>&1 | tee "$job_dir/log"
code=${PIPESTATUS[0]}
echo "The PHPP export has ended. You can close this window."
echo "$code" >"$job_dir/exit_code.new" && mv "$job_dir/exit_code.new" "$job_dir/exit_code"
JOB
} >"$job_dir/job.sh"

osascript \
    -e 'on run argv' \
    -e 'tell application "Terminal" to do script (item 1 of argv)' \
    -e 'end run' \
    "$(printf '%q %q' "$BASH" "$job_dir/job.sh")" >/dev/null
opened=$?

deadline=$((SECONDS + start_timeout))
until [ -d "$job_dir/started" ]; do
    if [ "$opened" -ne 0 ] || [ "$SECONDS" -ge "$deadline" ]; then
        # -- If this fails, the job has started just now.
        mkdir "$job_dir/started" 2>/dev/null || break
        [ "$opened" -ne 0 ] && fail "PHX could not open a Terminal window for the PHPP export. Nothing was written to the workbook. Please allow Rhino to control Terminal in System Settings, Privacy and Security, Automation, then try again."
        fail "The PHPP export did not start in Terminal within ${start_timeout} seconds. Nothing was written to the workbook. Please check the Terminal window, then try again."
    fi
    sleep 0.2
done

pid=$(cat "$job_dir/pid")
while [ ! -f "$job_dir/exit_code" ]; do
    if ! kill -0 "$pid" 2>/dev/null; then
        # -- The job may have written its exit code just before it ended.
        [ -f "$job_dir/exit_code" ] && break
        cat "$job_dir/log" 2>/dev/null
        fail "The PHPP export was stopped before its end, because its Terminal window was closed. The workbook may be incomplete. Close it without saving, then open it again."
    fi
    sleep 0.2
done

cat "$job_dir/log"
exit "$(cat "$job_dir/exit_code")"
