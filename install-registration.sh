#!/bin/sh
set -eu

usage() {
    printf '%s\n' "Usage: $0 [--port N] [--label L] [--install] [/absolute/path/to/search-index]"
    printf '%s\n' "       $0 [--port N] [--label L] --resident [/absolute/path/to/search-index]"
    printf '%s\n' "Unset values come from the profile (<data>/profile.toml): the index from"
    printf '%s\n' "paths.indexes/library.store/library.index_profile, --port from services.door_port,"
    printf '%s\n' "--label from services.label_prefix + .door; without a profile 8765 and"
    printf '%s\n' "org.belegwerk.door. 'uv run --no-sync bw-door settings' prints what the door would use."
}

shell_quote() {
    printf "'"
    printf '%s' "$1" | sed "s/'/'\\\\''/g"
    printf "'"
}

xml_escape() {
    printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'
}

install=false
resident=false
port=
label=
index_dir=
while [ "$#" -gt 0 ]; do
    case "$1" in
        -h|--help)
            usage
            exit 0
            ;;
        --install) install=true ;;
        --resident) resident=true ;;
        --port|--label)
            if [ "$#" -lt 2 ]; then
                usage >&2
                exit 2
            fi
            if [ "$1" = --port ]; then port=$2; else label=$2; fi
            shift
            ;;
        -*)
            usage >&2
            exit 2
            ;;
        *)
            if [ -n "$index_dir" ]; then
                usage >&2
                exit 2
            fi
            index_dir=$1
            ;;
    esac
    shift
done

if [ "$install" = true ] && [ "$resident" = true ]; then
    usage >&2
    exit 2
fi

case "$index_dir" in
    ''|/*) ;;
    *)
        printf '%s\n' "error: index directory must be an absolute path: $index_dir" >&2
        exit 2
        ;;
esac

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
uv_bin=$(command -v uv || true)
if [ -z "$uv_bin" ]; then
    printf '%s\n' "error: uv must be on PATH (the door reads its profile through it)" >&2
    exit 1
fi

# Precedence: these flags > profile > generic default; `bw-door settings` resolves the last two.
if [ -n "$index_dir" ]; then
    door_settings=$("$uv_bin" run --no-sync --directory "$script_dir" bw-door settings --index "$index_dir")
else
    door_settings=$("$uv_bin" run --no-sync --directory "$script_dir" bw-door settings)
fi
eval "$door_settings"
port=${port:-$door_port}
label=${label:-$door_label}

case "$port" in
    ''|*[!0-9]*)
        printf '%s\n' "error: --port must be a number: $port" >&2
        exit 2
        ;;
esac
if [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
    printf '%s\n' "error: --port must be 1-65535: $port" >&2
    exit 2
fi
case "$label" in
    ''|*[!A-Za-z0-9.-]*)
        printf '%s\n' "error: --label may hold only letters, digits, dots and dashes: $label" >&2
        exit 2
        ;;
esac

if [ "$resident" = true ]; then
    log_dir=$door_log_dir
    agent_dir=$HOME/Library/LaunchAgents
    plist=$agent_dir/$label.plist
    uid=$(id -u)
    mkdir -p "$agent_dir" "$log_dir"
    index_arguments=
    if [ -n "$index_dir" ]; then
        index_arguments="<string>--index</string><string>$(xml_escape "$index_dir")</string>"
    fi
    data_environment=
    if [ -n "${BELEGWERK_DATA-}" ]; then
        data_environment="<key>EnvironmentVariables</key><dict><key>BELEGWERK_DATA</key><string>$(xml_escape "$data_dir")</string></dict>"
    fi
    cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$(xml_escape "$label")</string>
  <key>ProgramArguments</key><array>
    <string>$(xml_escape "$uv_bin")</string><string>run</string><string>--no-sync</string><string>--directory</string>
    <string>$(xml_escape "$script_dir")</string><string>bw-door</string><string>serve</string>
    <string>--http</string><string>127.0.0.1:$port</string>$index_arguments
  </array>
  <key>WorkingDirectory</key><string>$(xml_escape "$script_dir")</string>
  $data_environment
  <key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$(xml_escape "$log_dir/resident.log")</string>
  <key>StandardErrorPath</key><string>$(xml_escape "$log_dir/resident.log")</string>
</dict></plist>
EOF
    launchctl bootout "gui/$uid/$label" 2>/dev/null || true
    launchctl bootstrap "gui/$uid" "$plist"
    launchctl kickstart -k "gui/$uid/$label"
    printf '%s\n' "Resident door installed at http://127.0.0.1:$port/mcp"
    printf '%s\n' "launchd plist: $plist"
    exit 0
fi

if [ "$install" = true ]; then
    if [ -n "$index_dir" ]; then
        claude mcp add belegwerk -- \
            uv run --no-sync --directory "$script_dir" bw-door --index "$index_dir"
    else
        claude mcp add belegwerk -- uv run --no-sync --directory "$script_dir" bw-door
    fi
    printf '%s\n' "Claude Code registration installed."
    printf '%s\n' "Registration takes effect in the NEXT app process."
    exit 0
fi

printf '%s\n\n' "Resident door installation (operator runs this once):"
printf '%s' "./install-registration.sh --resident --port $port --label $label"
if [ -n "$index_dir" ]; then
    printf ' '
    shell_quote "$index_dir"
fi
printf '\n\n'
printf '%s\n\n' "Claude Code command (after resident launch):"
printf '%s' "claude mcp add --transport http belegwerk http://127.0.0.1:$port/mcp --scope user"
printf '\n\n'
printf '%s\n' "Codex ~/.codex/config.toml snippet (after resident launch):"
printf '%s\n' '[mcp_servers.belegwerk]'
printf '%s' 'url = "http://127.0.0.1:'
printf '%s' "$port"
printf '%s\n\n' '/mcp"'
printf '%s\n' "Registration takes effect in NEW app processes only."
printf '%s\n' "This script has not changed any registration."
