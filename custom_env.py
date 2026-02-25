Import("env", "projenv")

SMARTCONFIG_KEY_LEN=16

# Install missed package
env.Execute("$PYTHONEXE -m pip install python-dotenv")

try:
    import os
    import json
    import hashlib
    from dotenv import load_dotenv
    load_dotenv()

    print("Current CLI targets", COMMAND_LINE_TARGETS)
    print("Current Build targets", BUILD_TARGETS)

    import gzip
    import urllib.request

    # Download the pre-built webpage.gz from embedded-web-ui releases (cached locally).
    # Then inject the WiFi reconnect delay setting section and produce webpage.bin.
    WEBPAGE_GZ_URL = 'https://github.com/SvitloPulse/embedded-web-ui/releases/latest/download/webpage.gz'
    local_gz = 'webpage.gz'
    bin_output = 'webpage.bin'

    # Small settings block injected before </body>.
    # Uses PicoCSS classes that are already inlined in the original page.
    SETTINGS_INJECT = (
        '<div class="container" style="max-width:600px">'
        '<hr>'
        '<section>'
        '<h4>&#9881; Налаштування</h4>'
        '<label for="sb-wd">'
        'Затримка підключення до WiFi (хвилини)'
        '<small>Скільки хвилин чекати після подачі живлення перед підключенням до WiFi'
        ' (0\u00a0=\u00a0одразу)</small>'
        '<input type="number" id="sb-wd" name="sb-wd" min="0" max="60" value="0">'
        '</label>'
        '<button id="sb-btn" onclick="sbSave()">&#128190; Зберегти</button>'
        '<small id="sb-msg"></small>'
        '</section>'
        '</div>'
        '<script>'
        '(function(){'
        'fetch(\'/api/config\').then(function(r){return r.json();}).then(function(d){'
        'document.getElementById(\'sb-wd\').value=d.wifi_reconnect_delay_min||0;'
        '}).catch(function(){});'
        'window.sbSave=function(){'
        'var btn=document.getElementById(\'sb-btn\');'
        'var msg=document.getElementById(\'sb-msg\');'
        'var val=parseInt(document.getElementById(\'sb-wd\').value,10);'
        'if(isNaN(val)||val<0||val>60){msg.textContent=\'Введіть значення від 0 до 60\';return;}'
        'btn.disabled=true;'
        'fetch(\'/api/config\',{method:\'POST\',headers:{\'Content-Type\':\'application/json\'},'
        'body:JSON.stringify({wifi_reconnect_delay_min:val})})'
        '.then(function(r){msg.textContent=r.ok'
        '?\'Збережено! Набере чинності після перезавантаження.\''
        ':\'Помилка збереження\';})'
        '.catch(function(){msg.textContent=\'Помилка з\u02bcєднання\';})'
        '.then(function(){btn.disabled=false;setTimeout(function(){msg.textContent=\'\';},4000);});'
        '};'
        '})();'
        '</script>'
    ).encode('utf-8')

    if not os.path.exists(local_gz):
        print(f'Downloading webpage from {WEBPAGE_GZ_URL} ...')
        try:
            urllib.request.urlretrieve(WEBPAGE_GZ_URL, local_gz)
            print(f'Downloaded {local_gz} ({os.path.getsize(local_gz)} B)')
        except Exception as _dl_err:
            print(f'ERROR: Could not download webpage.gz: {_dl_err}')
            if not os.path.exists(bin_output):
                raise RuntimeError(f'webpage.bin not available and download failed: {_dl_err}')

    if os.path.exists(local_gz):
        _html = gzip.decompress(open(local_gz, 'rb').read())
        _html = _html.replace(b'</body>', SETTINGS_INJECT + b'</body>')
        open(bin_output, 'wb').write(gzip.compress(_html, compresslevel=9))
        print(f'Generated {bin_output} ({os.path.getsize(bin_output)} B)')
    elif not os.path.exists(bin_output):
        raise RuntimeError('webpage.bin not available')

    svitlobot_api = os.environ.get('SB_SVITLOBOT_API')
    svitlobot_key = os.environ.get('SB_SVITLOBOT_KEY')
    smartconfig_key = os.environ.get('SB_SMARTCONFIG_KEY')
    wifi_ssid = os.environ.get('SB_WIFI_SSID')
    wifi_password = os.environ.get('SB_WIFI_PWD')
    ping_target = os.environ.get('SB_PING_TARGET')

    if smartconfig_key and len(smartconfig_key) != SMARTCONFIG_KEY_LEN:
        raise RuntimeError('Invalid SmartConfig key. Must be 16 characters long')
    with open('src/config.hpp', 'w') as f:
        f.write('#pragma once\n')
        f.write('\n')
        f.write(f'#define SB_SVITLOBOT_API "{svitlobot_api}"\n') if svitlobot_api else None
        f.write(f'#define SB_SVITLOBOT_KEY "{svitlobot_key}"\n') if svitlobot_key else None
        f.write(f'#define SB_SMARTCONFIG_KEY "{smartconfig_key}"\n') if smartconfig_key else None
        f.write(f'#define SB_WIFI_SSID "{wifi_ssid}"\n') if wifi_ssid else None
        f.write(f'#define SB_WIFI_PWD "{wifi_password}"\n') if wifi_password else None
        f.write(f'#define SB_PING_TARGET "{ping_target}"\n') if ping_target else None
        f.write('\n')
    platform = env.PioPlatform()
    board = env.BoardConfig()
    pioenv = env['PIOENV']
    mcu = board.get("build.mcu", "esp32")
    UPLOADER=os.path.join(
        platform.get_package_dir("tool-esptoolpy") or "", "esptool")
    offset_image_pairs = []
    for image in env.get("FLASH_EXTRA_IMAGES", []):
        offset_image_pairs += [str(image[0]), env.subst(image[1])]
    merged_bin = f"$BUILD_DIR/{pioenv}-$PROGNAME-merged.bin"
    env.AddPostAction(
        "$BUILD_DIR/${PROGNAME}.bin",
        env.VerboseAction(" ".join([
            "$PYTHONEXE", UPLOADER, 
            "--chip", mcu, 
            "merge-bin", 
            "-o", merged_bin,
            "--flash-mode", "${__get_board_flash_mode(__env__)}",
            "--flash-size", board.get("upload.flash_size", "detect"),
            str(env.subst("$ESP32_APP_OFFSET")),
            "$BUILD_DIR/${PROGNAME}.bin",
        ] + offset_image_pairs), "Merging firmware files to $BUILD_DIR/$PROGNAME-merged.bin")
    )

    def generate_manifest_json(source, target, env):
        extra_images = env.get("FLASH_EXTRA_IMAGES", [])
        bootloader_def = extra_images[0]
        with open(env.subst(merged_bin), 'rb') as f:
            data = f.read()
            sha256 = hashlib.sha256(data).hexdigest()

        manifest = dict(boardId=pioenv, boardName=board.get("name", pioenv), chipId=mcu, files=[
            dict(name=env.subst(f"{pioenv}-$PROGNAME-merged.bin"), offset=bootloader_def[0], sha256=sha256),
        ])
        with open(env.subst(f"$BUILD_DIR/{pioenv}-manifest.json"), 'w') as f:
            json.dump(manifest, f, indent=4)

    env.AddPostAction("$BUILD_DIR/${PROGNAME}.bin", generate_manifest_json)

except ImportError:
    raise RuntimeError('Unable to set custom CXX flags')