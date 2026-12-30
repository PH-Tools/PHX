#!/usr/bin/env bash
# Runs the PHPP export in a new Terminal window, waits for it, and prints what it printed.
# The Terminal is needed on MacOS because Rhino cannot get permission to control Excel.
#
# The export runs as a job script in Terminal, and the two sides share a temporary folder:
#   job.sh          what Terminal runs
#   pid             process number of the job
#   pending/        removed by the job when it starts, or by this script when it gives up waiting. Only one of
#                   them can remove it, and nothing makes it again, so a job that starts too late does nothing.
#   stdout, stderr  what the export printed
#   exit_code       written when the export ends
# If the process is gone and there is no 'exit_code', the window was closed.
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
case $start_timeout in
    *[!0-9]*) start_timeout=60 ;;
esac
start_timeout=$((10#$start_timeout))

# -- '%q' keeps each value on one line, so that none can start a line like a message does.
echo Using:
printf -- '- Path: %q\n' "$exe_path"
printf -- '- Python: %q\n' "$python_exe_path"
printf -- '- Script: %q\n' "$python_script_path"
printf -- '- HBJSON: %q\n' "$hbjson_file_path"
printf -- '- Variants: %q\n' "$activate_variants"
printf -- '- Clear stale: %q\n' "$clear_stale"

# Print an error message for 'PHX/run.py', in the format of 'PHX/_phpp_messages.py', and stop.
# The text must be plain ASCII, with no quotes or backslashes. The export may have stopped within a line.
fail() {
    printf '\nPHX-MESSAGE {"level": "error", "text": "%s"}\n' "$1"
    exit 1
}

job_dir=$(mktemp -d "${TMPDIR:-/tmp}/phx-phpp.XXXXXX") && mkdir "$job_dir/pending" ||
    fail "PHX could not make a temporary folder for the PHPP export. Nothing was written to the workbook."

# -- Runs however this script ends, also when it is terminated: then the job must not start any more.
clean_up() {
    local running
    rmdir "$job_dir/pending" 2>/dev/null
    running=$(jobs -pr) # -- osascript, if it is still waiting
    [ -n "$running" ] && kill $running 2>/dev/null
    rm -f "$job_dir/job.sh" "$job_dir/pid" "$job_dir/stdout" "$job_dir/stderr" "$job_dir/exit_code" \
        "$job_dir/exit_code.new" "$job_dir/osascript"
    rmdir "$job_dir" 2>/dev/null
}
trap clean_up EXIT

# -- Here '%q' quotes each value for the shell that reads the job, whatever characters a path has.
{
    printf 'job_dir=%q\n' "$job_dir"
    printf 'exe_path=%q\n' "$exe_path"
    printf 'command=(%q %q %q' "$python_exe_path" "$python_script_path" "$hbjson_file_path"
    [ -n "$activate_variants" ] && printf ' %q' "$activate_variants"
    [ -n "$clear_stale" ] && printf ' %q' "$clear_stale"
    printf ')\n'
    cat <<'JOB'
echo $$ >"$job_dir/pid" && rmdir "$job_dir/pending" || {
    echo "Grasshopper stopped waiting for this PHPP export, so it was not started."
    exit 1
}
echo "Grasshopper is waiting for this PHPP export. To stop the export, close this window."
cd "$exe_path"
export PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8
# -- Show stdout and stderr in this window (4), and keep each in its own file.
exec 4>&1
{
    "${command[@]}" 2>&1 1>&3 4>&- | tee "$job_dir/stderr" >&4
    result=("${PIPESTATUS[@]}")
    [ "${result[1]}" -eq 0 ] || rm -f "$job_dir/stderr"
    exit "${result[0]}"
} 3>&1 | tee "$job_dir/stdout"
result=("${PIPESTATUS[@]}")
# -- Without all of the output, the launcher must not report a good export. A missing file tells it.
[ "${result[1]}" -eq 0 ] || rm -f "$job_dir/stdout"
echo "${result[0]}" >"$job_dir/exit_code.new" && mv "$job_dir/exit_code.new" "$job_dir/exit_code"
echo "The PHPP export has ended. You can close this window."
JOB
} >"$job_dir/job.sh"

# -- In the background, because it waits while macOS asks the user for permission. Its stderr goes to a file:
# -- if it held on to this script's stderr, Rhino would wait for it.
osascript \
    -e 'on run argv' \
    -e 'tell application "Terminal" to do script (item 1 of argv)' \
    -e 'end run' \
    "$(printf '%q %q' "$BASH" "$job_dir/job.sh")" >/dev/null 2>"$job_dir/osascript" &
opener=$!
opener_ended=

deadline=$((SECONDS + start_timeout))
while [ -d "$job_dir/pending" ]; do
    problem=
    if [ -z "$opener_ended" ] && ! kill -0 "$opener" 2>/dev/null; then
        opener_ended=yes
        wait "$opener" ||
            problem="PHX could not open a Terminal window for the PHPP export. Nothing was written to the workbook. Please allow Rhino to control Terminal in System Settings, Privacy and Security, Automation, then try again."
    fi
    if [ -z "$problem" ] && [ "$SECONDS" -ge "$deadline" ]; then
        problem="The PHPP export did not start in Terminal within ${start_timeout} seconds. Nothing was written to the workbook. If macOS asks to let Rhino control Terminal, please allow it, then try again."
    fi
    if [ -n "$problem" ]; then
        # -- If this fails, the job has started just now.
        rmdir "$job_dir/pending" 2>/dev/null || break
        cat "$job_dir/osascript" >&2
        fail "$problem"
    fi
    sleep 0.2
done

print_output() {
    cat "$job_dir/stderr" >&2 && cat "$job_dir/stdout"
}

pid=$(cat "$job_dir/pid")
while [ ! -f "$job_dir/exit_code" ]; do
    if ! kill -0 "$pid" 2>/dev/null; then
        # -- The job may have written its exit code just before it ended.
        [ -f "$job_dir/exit_code" ] && break
        print_output
        fail "The PHPP export was stopped before its end, because its Terminal window was closed. The workbook may be incomplete. Close it without saving, then open it again. If Excel no longer recalculates by itself, choose Automatic under Formulas, Calculation Options, or run the export again. This setting belongs to Excel, so closing the workbook does not change it."
    fi
    sleep 0.2
done

print_output ||
    fail "The PHPP export has ended, but PHX could not read its messages. Please check the workbook before you save it."
exit "$(cat "$job_dir/exit_code")"
