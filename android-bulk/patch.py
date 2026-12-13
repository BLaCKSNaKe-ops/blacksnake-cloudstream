#!/usr/bin/env python3
"""Apply a version-checked personal patch to official CloudStream v4.9.1."""
from pathlib import Path
import re
import sys
root = Path(sys.argv[1])
changes = {}
def replace(path, old, new):
    p = root / path
    text = changes.get(p, p.read_text(encoding="utf-8"))
    if text.count(old) != 1:
        raise SystemExit(f"Unexpected upstream source: {path}: expected one patch marker")
    changes[p] = text.replace(old, new, 1)
replace("app/src/main/java/com/lagradost/cloudstream3/ui/settings/extensions/PluginsFragment.kt", "downloadAllButton?.isVisible = BuildConfig.DEBUG", "downloadAllButton?.isVisible = true")
replace("app/build.gradle.kts", 'applicationId = "com.lagradost.cloudstream3"', 'applicationId = "com.lagradost.cloudstream3.blacksnake.tv"')
main = "app/src/main/java/com/lagradost/cloudstream3/MainActivity.kt"
replace(main, "/*val autoDownloadPlugin = AutoDownloadMode.getEnum(", "val autoDownloadPlugin = AutoDownloadMode.getEnum(")
replace(main, "                    }*/", "                    }")
screen = "app/src/main/java/com/lagradost/cloudstream3/ui/settings/extensions/ExtensionsScreen.kt"
replace(screen, "        val activeRepository = state.pluginFilter.repository", """        val activeRepository = state.pluginFilter.repository
        if (state.searchPlugins && activeRepository != null) {
            val missingCount = state.plugins.data.values.count {
                it.repository == activeRepository && it.downloadLocation == null &&
                    it.source != null && it.info.status != PROVIDER_STATUS_DOWN
            }
            if (missingCount > 0) {
                WhiteButton(
                    text = "Tümünü indir (" + missingCount + ")",
                    onClick = {
                        onAction(ExtensionsAction.DownloadMissingPlugins(activeRepository))
                    }
                )
            }
        }""")
vm = "shared/src/commonMain/kotlin/com/lagradost/cloudstream4/viewmodels/ExtensionsViewModel2.kt"
replace(vm, "    object UpdateAllPlugins : ExtensionsAction()", """    object UpdateAllPlugins : ExtensionsAction()
    data class DownloadMissingPlugins(val repository: Uuid) : ExtensionsAction()""")
replace(vm, "            ExtensionsAction.UpdateAllPlugins -> {", """            is ExtensionsAction.DownloadMissingPlugins -> {
                viewModelScope.launch {
                    updateAllPlugins(action.repository)
                }
            }
            ExtensionsAction.UpdateAllPlugins -> {""")
replace(vm, "    private suspend fun updateAllPlugins() = updatePluginsDispatcher.launch {", "    private suspend fun updateAllPlugins(missingRepository: Uuid? = null) = updatePluginsDispatcher.launch {")
replace(vm, "        val plugins = state.value.plugins.data.values.filter { it.downloadLocation != null }", """        val plugins = state.value.plugins.data.values.filter {
            if (missingRepository == null) {
                it.downloadLocation != null
            } else {
                it.repository == missingRepository && it.downloadLocation == null &&
                    it.source != null &&
                    it.info.status != com.lagradost.cloudstream3.PROVIDER_STATUS_DOWN
            }
        }""")
for p in (root / "app/src").glob("**/res/values*/strings.xml"):
    text = p.read_text(encoding="utf-8")
    text, count = re.subn(r'(<string name="app_name"[^>]*>).*?(</string>)', lambda m: m[1] + 'CloudStream Toplu TV' + m[2], text, flags=re.S)
    if count:
        changes[p] = text
for p, text in changes.items():
    p.write_text(text, encoding="utf-8")
print(f"Patched {len(changes)} files. Automatic downloads stay opt-in.")

