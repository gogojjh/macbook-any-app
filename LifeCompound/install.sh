#!/bin/bash
# 安装 LifeCompound：把技能链接到 ~/.claude/skills/life-compound，并建好数据目录。可以重复运行。
# 加 --app 时再生成一个“Life 人生路线”快捷方式（只支持 macOS），双击它就重新生成并打开人生路线网页。
set -euo pipefail

MAKE_APP=0
for arg in "$@"; do
    case "$arg" in
        --app) MAKE_APP=1 ;;
        *) echo "不认识的参数：${arg}。可以用的只有 --app。" >&2; exit 1 ;;
    esac
done
if [ "$MAKE_APP" = 1 ] && [ "$(uname)" != "Darwin" ]; then
    echo "快捷方式只支持 macOS。不加 --app 再运行一次。" >&2
    exit 1
fi

HERE="$(cd -P "$(dirname "$0")" && pwd)"
SKILLS="$HOME/.claude/skills"
LINK="$SKILLS/life-compound"
DATA="${LIFECOMPOUND_HOME:-$HOME/Documents/LifeCompound}"

if ! command -v python3 >/dev/null 2>&1; then
    echo "没有找到 python3，请先安装 Python 3.9 或更新的版本。" >&2
    exit 1
fi

mkdir -p "$SKILLS"
if [ -L "$LINK" ]; then
    OLD="$(readlink "$LINK")"
    if [ "$OLD" != "$HERE/skill" ]; then
        echo "原来的链接指向 ${OLD}，现在改为指向这里。"
    fi
    rm "$LINK"
elif [ -e "$LINK" ]; then
    echo "${LINK} 已经存在，而且不是符号链接。请先把它移走，再重新运行。" >&2
    exit 1
fi
ln -s "$HERE/skill" "$LINK"
echo "已链接技能：$LINK -> $HERE/skill"

"$HERE/skill/lc" init

echo
echo "安装完成：$("$HERE/skill/lc" --version)"
echo "数据在 ${DATA}，不在代码仓库里。"
case "$DATA" in
    "$HOME/Documents"/*|"$HOME/Desktop"/*)
        echo "提醒：如果打开了 iCloud 的“桌面与文稿文件夹”同步，这个目录会被上传到 iCloud。"
        echo "不想上传的话，换一个数据目录：在 ~/.claude/settings.json 的 env 里加上 LIFECOMPOUND_HOME，"
        echo "Claude Code 的会话才会用它；终端里也设成同一个值，再重新运行本脚本。"
        ;;
esac
echo "下一步：新开一个 Claude Code 会话，说“初始化人生复利计算器”。"

# 快捷方式是 osacompile 生成的小程序，它运行包里的 route.sh：先 lc render，再用默认浏览器打开 route.html。
# 不能只放一个脚本当可执行文件：那样的 app 没有签名，macOS 不会问就直接拒绝它读“文稿”文件夹。
APP_ID="local.lifecompound.route"
APP_NAME="Life 人生路线"
# 一个 .app 是不是本脚本生成的，看它的标识。
is_ours() {
    [ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$1/Contents/Info.plist" 2>/dev/null)" = "$APP_ID" ]
}
# 把一个路径写成单引号括起来的 shell 字面量。不用 printf %q，它会把中文拆成一个个字节。
quoted() {
    printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}
make_app() {
    local dir="${LIFECOMPOUND_APP_DIR:-/Applications}"
    local app="$dir/$APP_NAME.app"
    local plist="$app/Contents/Info.plist"
    if [ -e "$app" ]; then
        if ! is_ours "$app"; then
            echo "${app} 已经存在，而且不是本脚本生成的。请先把它移走，再重新运行。" >&2
            exit 1
        fi
        rm -rf "$app"
    fi
    # 0.4.0 最早生成的快捷方式叫“人生路线”，是本脚本生成的就换成新名字。
    local old="$dir/人生路线.app"
    if [ -e "$old" ] && is_ours "$old"; then
        rm -rf "$old"
        echo "已删除旧名字的快捷方式：$old"
    fi
    local version
    version="$("$HERE/skill/lc" --version | awk '{print $2}')"
    # osacompile 成功时也会往错误输出里写一行签名提示，只在失败时才给用户看。
    local out
    if ! out="$(osacompile -o "$app" \
            -e 'do shell script quoted form of POSIX path of (path to resource "route.sh")' 2>&1)"; then
        echo "$out" >&2
        echo "没能生成快捷方式。" >&2
        exit 1
    fi
    plutil -replace CFBundleName -string "$APP_NAME" "$plist"
    plutil -replace CFBundleIdentifier -string "$APP_ID" "$plist"
    plutil -replace CFBundleShortVersionString -string "$version" "$plist"
    plutil -replace CFBundleVersion -string "$version" "$plist"
    plutil -replace NSHumanReadableCopyright -string "© $(date +%Y) James Jiao" "$plist"
    plutil -replace LSUIElement -bool true "$plist"
    plutil -replace NSDocumentsFolderUsageDescription -string \
        "$APP_NAME 要读取 LifeCompound 的代码和数据，才能重新生成人生路线网页。" "$plist"
    {
        echo '#!/bin/bash'
        echo '# “Life 人生路线”快捷方式的启动脚本，由 LifeCompound/install.sh --app 生成，不要手改。'
        echo "LC=$(quoted "$HERE/skill/lc")"
        # 从访达启动时读不到终端里的环境变量，数据目录改过的话要写在这里。
        if [ -n "${LIFECOMPOUND_HOME:-}" ]; then
            echo "export LIFECOMPOUND_HOME=$(quoted "$LIFECOMPOUND_HOME")"
        fi
        cat <<'EOF'
DATA="${LIFECOMPOUND_HOME:-$HOME/Documents/LifeCompound}"
alert() {
    osascript -e 'on run argv' -e 'display alert "人生路线没有打开" message (item 1 of argv)' -e 'end run' "$1"
}
if [ ! -x "$LC" ]; then
    alert "找不到 LifeCompound 的代码：${LC}。代码搬了位置的话，到新位置重新运行 LifeCompound/install.sh --app。"
elif OUT="$("$LC" render 2>&1)"; then
    open "$DATA/route.html"
else
    case "$OUT" in
        *"Operation not permitted"*)
            OUT="macOS 没有允许“Life 人生路线”读取代码或数据所在的文件夹。到“系统设置 > 隐私与安全性 > 文件与文件夹”里找到“Life 人生路线”，打开“文稿文件夹”，再双击一次。

$OUT" ;;
    esac
    alert "$OUT"
fi
exit 0
EOF
    } > "$app/Contents/Resources/route.sh"
    chmod +x "$app/Contents/Resources/route.sh"
    # 改过 Info.plist、加了文件之后原来的签名就失效了，在本机重新做一个临时签名。
    codesign --force --sign - "$app" 2>/dev/null
    echo
    echo "已生成快捷方式：$app"
    echo "双击它就会重新生成并打开人生路线网页，也可以把它拖到程序坞。"
    echo "第一次打开时 macOS 会问是否允许“${APP_NAME}”访问“文稿”文件夹，代码或数据在那里的话要选“允许”。"
}
if [ "$MAKE_APP" = 1 ]; then
    make_app
fi
