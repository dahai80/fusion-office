import { AbilityConstant, UIAbility, Want, common } from '@kit.AbilityKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { window } from '@kit.ArkUI';
import { loopbackServer } from '../loopback/LoopbackServer';

const DOMAIN: number = 0x0000;
const TAG: string = 'FusionOffice';

export default class EntryAbility extends UIAbility {
    onCreate(want: Want, launchParam: AbilityConstant.LaunchParam): void {
        hilog.info(DOMAIN, TAG, 'onCreate');
        // Fire-and-forget: the Web view polls getPort() via AppView route
        // params only after the user navigates, so slow listen is harmless.
        loopbackServer.start(this.context as common.UIAbilityContext).then((port: number) => {
            hilog.info(DOMAIN, TAG, 'loopback ready on %{public}d', port);
        }).catch((err: BusinessError) => {
            hilog.error(DOMAIN, TAG, 'loopback start failed: %{public}s', JSON.stringify(err));
        });
    }

    onDestroy(): void {
        loopbackServer.stop().catch((err: BusinessError) => {
            hilog.error(DOMAIN, TAG, 'loopback stop failed: %{public}s', JSON.stringify(err));
        });
    }

    onWindowStageCreate(windowStage: window.WindowStage): void {
        windowStage.loadContent('pages/Home', (err) => {
            if (err.code) {
                hilog.error(DOMAIN, TAG, 'loadContent failed: %{public}s', JSON.stringify(err));
                return;
            }
            hilog.info(DOMAIN, TAG, 'loadContent done');
        });
    }

    onForeground(): void {
        hilog.info(DOMAIN, TAG, 'onForeground');
    }

    onBackground(): void {
        hilog.info(DOMAIN, TAG, 'onBackground');
    }
}
