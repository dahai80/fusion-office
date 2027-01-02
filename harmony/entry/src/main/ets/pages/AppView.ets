import { webview } from '@kit.ArkWeb';
import { router } from '@kit.ArkUI';
import { BusinessError } from '@kit.BasicServicesKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { loopbackServer } from '../loopback/LoopbackServer';
import { appNameOf } from '../catalog/AppCatalog';

const DOMAIN: number = 0x0000;
const TAG: string = 'FusionOffice';

@Entry
@Component
struct AppView {
    controller: webview.WebviewController = new webview.WebviewController();
    @State src: string = '';
    @State title: string = '';

    aboutToAppear(): void {
        const params = router.getParams() as Record<string, string>;
        const app: string = params !== undefined && params.app !== undefined ? params.app : '';
        const port: number = loopbackServer.getPort();
        this.title = appNameOf(app);
        this.src = `http://127.0.0.1:${port}/${app}/index.html`;
        hilog.info(DOMAIN, TAG, 'AppView %{public}s -> %{public}s', app, this.src);
    }

    private handleBack(): void {
        if (this.controller.accessBackward()) {
            this.controller.backward();
        } else {
            router.back();
        }
    }

    onBackPress(): boolean {
        if (this.controller.accessBackward()) {
            this.controller.backward();
            return true;
        }
        return false;
    }

    build() {
        Column() {
            Row() {
                Text('‹')
                    .fontSize(26)
                    .width(36)
                    .onClick(() => {
                        this.handleBack();
                    })
                Text(this.title)
                    .fontSize(18)
                    .fontWeight(FontWeight.Medium)
                    .layoutWeight(1)
            }
            .height(48)
            .padding({ left: 8, right: 16 })
            .width('100%')
            Web({ src: this.src, controller: this.controller })
                .javaScriptAccess(true)
                .domStorageAccess(true)
                .databaseAccess(true)
                .fileAccess(true)
                .zoomAccess(false)
                .cacheMode(CacheMode.Default)
                .onErrorReceive((event) => {
                    if (event) {
                        hilog.error(DOMAIN, TAG, 'web error: %{public}s', event.error.getErrorInfo());
                    }
                })
                .width('100%')
                .layoutWeight(1)
        }
        .width('100%')
        .height('100%')
        .backgroundColor('#FFFFFF')
    }
}
