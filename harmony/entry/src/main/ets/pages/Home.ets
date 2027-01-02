import { router } from '@kit.ArkUI';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { APP_CATALOG, AppEntry } from '../catalog/AppCatalog';

@Entry
@Component
struct Home {
    build() {
        Column() {
            Text('Fusion Office')
                .fontSize(28)
                .fontWeight(FontWeight.Bold)
                .margin({ top: 24, bottom: 4 })
            Text('Local-first office suite')
                .fontSize(14)
                .opacity(0.6)
                .margin({ bottom: 20 })
            List({ space: 12 }) {
                ForEach(APP_CATALOG, (app: AppEntry) => {
                    ListItem() {
                        Row() {
                            Column() {
                                Text(app.name)
                                    .fontSize(20)
                                    .fontWeight(FontWeight.Medium)
                                Text(app.description)
                                    .fontSize(14)
                                    .opacity(0.6)
                                    .margin({ top: 4 })
                            }
                            .alignItems(HorizontalAlign.Start)
                            .layoutWeight(1)
                            Text('›')
                                .fontSize(24)
                                .opacity(0.4)
                        }
                        .width('100%')
                        .padding(16)
                        .borderRadius(12)
                        .backgroundColor('#FFFFFF')
                        .onClick(() => {
                            router.pushUrl({ url: 'pages/AppView', params: { app: app.id } }).catch((err: Error) => {
                                hilog.error(0x0000, 'FusionOffice', 'nav failed: %{public}s', JSON.stringify(err));
                            });
                        })
                    }
                }, (app: AppEntry) => app.id)
            }
            .width('92%')
            .layoutWeight(1)
        }
        .width('100%')
        .height('100%')
        .backgroundColor('#F1F3F5')
    }
}
