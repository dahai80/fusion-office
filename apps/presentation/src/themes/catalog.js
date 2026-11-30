// The built-in themes. Each has a heading and body font, an effect scheme,
// title and body text styles, artwork for the master and its layouts (drawn
// from theme colors, so it follows every color change), and four variants:
// color schemes, light or dark, with their own background.
//
// A variant's colors are twelve hex values in scheme order: dark 1, light 1,
// dark 2, light 2, accents 1-6, hyperlink, followed hyperlink. A dark
// variant paints its background in dark 1 and its text in light 1.
import {
  ellipse,
  hrule,
  levelStyle,
  plainLevels,
  poly,
  rect,
  vrule,
} from "./design.js";
import { schemeFrom } from "./theme-xml.js";
import { C_00798C, C_00A6A6, C_0563C1, C_0B1F27, C_0B6E99, C_0D1024, C_0E1A33, C_0F1A26, C_0F2A4A, C_0F6B75, C_0F7C8C, C_10232A, C_111A14, C_120F1E, C_121B24, C_122A44, C_138A96, C_141A28, C_14303A, C_15111F, C_15171C, C_15284B, C_16191B, C_161B22, C_16323A, C_16A3A3, C_17271F, C_172A3A, C_18181B, C_181A2A, C_18222B, C_191D3D, C_19A5B8, C_1A1210, C_1A1714, C_1A1A24, C_1A1F1B, C_1A2030, C_1A2B3D, C_1A2E29, C_1A7BC0, C_1A9BB0, C_1B1B1D, C_1B1F3A, C_1B2533, C_1B2A22, C_1B2A3A, C_1C232B, C_1C2533, C_1C2833, C_1C74B8, C_1D1016, C_1D1A12, C_1D2433, C_1D2A1F, C_1D2B21, C_1D2B38, C_1D2B3A, C_1D2F55, C_1D3F63, C_1D4573, C_1D5F9A, C_1E1F22, C_1E2124, C_1E2224, C_1E252B, C_1F1729, C_1F1F2E, C_1F251F, C_1F2A1F, C_1F2A33, C_1F2A36, C_1F2C39, C_1F3550, C_1F3864, C_1F3A42, C_1F5C45, C_1F5F7A, C_1F5FA6, C_1F6F8B, C_1F7AC2, C_1F8A63, C_20A39E, C_221C38, C_22262A, C_22301A, C_22303A, C_23262E, C_232A26, C_23463F, C_241D33, C_24201E, C_245CE0, C_25303A, C_26261F, C_262A42, C_262B2E, C_26B5A6, C_27272B, C_29335C, C_2A1915, C_2A1A14, C_2A1D20, C_2A201C, C_2A2220, C_2A2230, C_2A241C, C_2A2533, C_2A2A2A, C_2A2A3A, C_2A6F97, C_2A9D8F, C_2AA876, C_2B2219, C_2B2330, C_2B2420, C_2B2620, C_2B2622, C_2B6CB0, C_2C2722, C_2C2A27, C_2C3740, C_2C3B45, C_2D1B2E, C_2D2233, C_2D352F, C_2D4A8A, C_2E2410, C_2E241F, C_2E2A33, C_2E3236, C_2E4057, C_2E7F93, C_2E8FA3, C_2E9E5B, C_2EA39B, C_2EE6C9, C_2F2427, C_2F5F8F, C_2F6F8F, C_2F6F9A, C_2F6FB0, C_2F7A52, C_2F7AA0, C_2F7F99, C_2F7F9A, C_2F8F6F, C_30211B, C_302B1E, C_30638E, C_315C48, C_33201C, C_33261A, C_33264A, C_33302E, C_34363B, C_35302D, C_38A169, C_39C3C6, C_39D0C0, C_3A1518, C_3A2230, C_3A2620, C_3A6F9A, C_3A7A9A, C_3A7FA8, C_3A8A3E, C_3A8FB7, C_3B66B5, C_3BB4C1, C_3C6670, C_3C7A5F, C_3D1F18, C_3D6370, C_3D7DD8, C_3E5A6E, C_3E5A7A, C_3E6A8E, C_3E7FAE, C_3EC1D3, C_3F2526, C_3F51B5, C_3F5F8A, C_3F5F8F, C_3F6B5A, C_3F6F6A, C_3F6F8F, C_3F7A3A, C_3F7A6A, C_3F7F5F, C_3F7F8F, C_3F7F9C, C_3F8A4F, C_3F8A7A, C_3F8F8A, C_3F8FB0, C_3F9E8F, C_3FA58F, C_3FC6C6, C_3FE0D0, C_41B3A3, C_42788F, C_44251F, C_44291F, C_44546A, C_4472C4, C_457B9D, C_46807A, C_4A5562, C_4A5A73, C_4A5D70, C_4A6278, C_4A6478, C_4A6B60, C_4A6FA5, C_4A7A5E, C_4A7A6A, C_4A7AA8, C_4A8296, C_4A86C7, C_4A8FA8, C_4A8FC7, C_4A90A8, C_4AA37D, C_4AA3A3, C_4B4FD1, C_4B5468, C_4B566E, C_4B5F73, C_4C5378, C_4C6155, C_4C9A6A, C_4CC9FF, C_4D5D68, C_4D628A, C_4D7AA0, C_4E5D73, C_4E5E4A, C_4F5A60, C_4F5A7A, C_4F6352, C_4F6378, C_4F6AA8, C_4F6B86, C_4F6E5A, C_4F6F8F, C_4F7A5A, C_4F7A8A, C_4F7FA3, C_4F8A3A, C_4F8A7A, C_4FB0C6, C_4FC0AD, C_4FD0D8, C_4FD1C5, C_50677F, C_55665B, C_55666F, C_565D64, C_56645C, C_577A6A, C_5A4A6A, C_5A548F, C_5A6773, C_5A6878, C_5A6E46, C_5A6F8A, C_5A7389, C_5A7F8A, C_5A7FD0, C_5A86C0, C_5A8A5A, C_5A8A9A, C_5A9A6A, C_5B3CC4, C_5B6AA8, C_5B7FBF, C_5B7FC7, C_5B8A6E, C_5B9BD5, C_5BB5A2, C_5C5248, C_5C946E, C_5C9E3F, C_5D4E60, C_5D6DBD, C_5D8A6E, C_5D8AA8, C_5E5A55, C_5E6F8F, C_5F7A99, C_5F7F3F, C_5F86D6, C_5F8A3F, C_5F8A6E, C_5FB3D6, C_5FBF8F, C_5FD3B8, C_5FD3FF, C_625A70, C_62624F, C_62685E, C_63A35C, C_669BBC, C_66A182, C_6A3D6E, C_6A4C7C, C_6A4C93, C_6A4F8F, C_6A4FA0, C_6A574D, C_6A5A48, C_6A5A4E, C_6A5A50, C_6A5A55, C_6A5A70, C_6A5A98, C_6A5AA0, C_6A5D85, C_6A6155, C_6A6476, C_6A64A8, C_6A6A50, C_6A6AA8, C_6A7A4A, C_6A8AA0, C_6A8F8A, C_6AA84F, C_6AB0A0, C_6B5222, C_6B5257, C_6B5FA3, C_6B625A, C_6B8299, C_6B8E6B, C_6BE38C, C_6C5B9E, C_6C63B5, C_6D4F7B, C_6D5A7E, C_6D6A9C, C_6D8F7A, C_6E1F2F, C_6E4A5E, C_6E4FD0, C_6E5044, C_6E5470, C_6E5A72, C_6E5A8F, C_6E5A90, C_6E5E3A, C_6E6252, C_6E6A4A, C_6E6A63, C_6E7F55, C_6E8B5D, C_6EA8FE, C_6EC3E8, C_6F58C9, C_6F5FB0, C_6F8296, C_6F8A3A, C_6F8F5A, C_6F8F7A, C_6F9BFF, C_6FA8FF, C_6FB0FF, C_6FB3A4, C_6FBF4E, C_6FC0E0, C_6FD1B0, C_6FD3C2, C_6FD8C8, C_70AD47, C_73595F, C_735E48, C_76594E, C_7A2E22, C_7A3A3E, C_7A3F5E, C_7A4F6A, C_7A4F6E, C_7A4FD6, C_7A5144, C_7A5A5C, C_7A5A6E, C_7A5A8A, C_7A5A8F, C_7A5EA8, C_7A63A8, C_7A6A8A, C_7A6AA0, C_7A6AA8, C_7A6AB8, C_7A848E, C_7A8A5A, C_7A8A7A, C_7A8A99, C_7AA0C0, C_7AA6D9, C_7AA7FF, C_7B5EA8, C_7C5C8F, C_7C80FF, C_7CC4A8, C_7D5BA6, C_7D6BA6, C_7D8A99, C_7D8EA0, C_7DD3A8, C_7F5AA0, C_7F8C6A, C_7F9CFF, C_7FA6D6, C_7FB0F0, C_7FB8FF, C_7FC4D8, C_7FC8C0, C_7FD0E8, C_7FD1A8, C_7FD1C8, C_7FD6FF, C_7FD8FF, C_7FE0C3, C_7FE0FF, C_805AD5, C_86A8EF, C_86B3A0, C_86B8C8, C_8A3B22, C_8A3F1F, C_8A3F3F, C_8A4A4A, C_8A5A6E, C_8A5A7A, C_8A5AA8, C_8A5BA8, C_8A5CC2, C_8A6A2F, C_8A6A5A, C_8A6A9A, C_8A6AA0, C_8A6E6E, C_8A6FA0, C_8A7A5A, C_8A7A60, C_8A7A6A, C_8A7A70, C_8A7F4E, C_8A8576, C_8A8A4E, C_8A8A6A, C_8A8F4E, C_8A8F99, C_8A8FB5, C_8A939C, C_8A98A0, C_8A9A3A, C_8A9A4E, C_8A9CFF, C_8AA0B8, C_8AA6C8, C_8AB8D0, C_8AB8FF, C_8AC0E0, C_8AD9D2, C_8AE07A, C_8BC34A, C_8BC78B, C_8C3A26, C_8C3B2E, C_8C5383, C_8C5A7A, C_8C7A5B, C_8CC4FF, C_8CCAF0, C_8CD0F0, C_8D5BA8, C_8E5AA8, C_8E7CC3, C_8EA2D0, C_8EE0F0, C_8F3D24, C_8F4B4B, C_8F5AD0, C_8F6BFF, C_8F6ED5, C_8F7F6A, C_8F8A5A, C_8F8FA8, C_8FA8E0, C_8FB0FF, C_8FB2FF, C_8FB3A3, C_8FB59A, C_8FB6C8, C_8FB82A, C_8FB8F0, C_8FC0C8, C_8FC7A4, C_8FC8F0, C_8FC9E8, C_8FD08A, C_8FD0E8, C_8FD0F0, C_8FD0FF, C_8FD18F, C_8FE0A8, C_8FE0FF, C_954F72, C_9A031E, C_9A3F22, C_9A4A3A, C_9A4F9F, C_9A7DC8, C_9A8A72, C_9A8A8A, C_9A8AD0, C_9AAB6A, C_9AB0E0, C_9AD07A, C_9AD0D8, C_9AE66E, C_9B4A5D, C_9B7BEA, C_9BE39B, C_9CB4FF, C_9CB8F0, C_9CC49A, C_9CC6FF, C_9DA0FF, C_9DB4D6, C_9DC0FF, C_9FC3E6, C_9FC7CF, C_9FD4E8, C_A08068, C_A08070, C_A08A4E, C_A08A5A, C_A08A7A, C_A0B0C8, C_A0B0FF, C_A0E0B0, C_A2401A, C_A274FF, C_A27A8A, C_A3445A, C_A3492F, C_A3664F, C_A3B545, C_A3C48A, C_A5A5A5, C_A5B6C8, C_A65555, C_A6AAD0, C_A7BBA5, C_A8452F, C_A8483C, C_A8553D, C_A8576E, C_A8763E, C_A8ACD6, C_A8AFB6, C_A8B4D0, C_A8B8C4, C_A8C088, C_A8C686, C_A8C890, C_A998E0, C_A9AFBB, C_A9B4BF, C_A9B8C6, C_A9BDE6, C_AAB2B7, C_AB92E0, C_AD4930, C_B04A4A, C_B04A5A, C_B0573A, C_B07A5A, C_B0B0B8, C_B0B6E8, C_B0BBA9, C_B0BEC8, C_B2A8D6, C_B2CFCF, C_B3262E, C_B3502A, C_B38A3E, C_B39DDB, C_B49AFF, C_B4A0D8, C_B4A6E8, C_B4C0B4, C_B5473D, C_B5476B, C_B5541F, C_B5543F, C_B5573F, C_B5574A, C_B5653F, C_B6A6E0, C_B6A8DC, C_B6B3C4, C_B6E33D, C_B7BAC0, C_B7E07A, C_B8573F, C_B85A7A, C_B8735C, C_B8862B, C_B88A3A, C_B8A0FF, C_B8A8F0, C_B8AED0, C_B8AFA8, C_B8B08A, C_B8B4AE, C_B8C08A, C_B8C0A0, C_B8C0E0, C_B98CF0, C_B99AC6, C_B9A2FF, C_B9D8A0, C_BC4B51, C_BCC8CA, C_BDB5A8, C_C0532F, C_C08A4B, C_C08B2C, C_C0A050, C_C0A8FF, C_C0B0F0, C_C0C8D0, C_C24E1B, C_C2504F, C_C2603A, C_C2692A, C_C2ADFF, C_C2AEF0, C_C2B8E8, C_C2BBB3, C_C3A0FF, C_C3A6F7, C_C44536, C_C45A4A, C_C49BFF, C_C4A265, C_C4A6F0, C_C4A8F0, C_C4B8A8, C_C58CF0, C_C5A0C8, C_C6B2FF, C_C6B8EC, C_C75F7A, C_C76F8F, C_C79AC0, C_C79AD0, C_C8504E, C_C8553D, C_C8A0FF, C_C8A8FF, C_C8B0F0, C_C8B4F0, C_C8B8A0, C_C8B8F5, C_C8B8FF, C_C8BCD6, C_C8BFA5, C_C8C08A, C_C8C0B0, C_C8C48A, C_C8C8A0, C_C8D8E8, C_C97B63, C_C9873B, C_C98A2B, C_C98A3A, C_C98B2E, C_C98C2E, C_C98F4A, C_C9A03E, C_C9A227, C_C9AED4, C_C9B0F5, C_C9B6F0, C_CDB4A8, C_D0573F, C_D08AA8, C_D0A0C0, C_D0A0C8, C_D0A8C8, C_D0A8E8, C_D0A8FF, C_D0B0D8, C_D0B0FF, C_D0B2BE, C_D0B4FF, C_D0B8F5, C_D0C090, C_D1495B, C_D29BF0, C_D4547A, C_D4B0CC, C_D4B170, C_D4B4FF, C_D5E6D8, C_D6457D, C_D6E07A, C_D6F0E5, C_D7EEF0, C_D84C6A, C_D8A0E8, C_D8A344, C_D8B0F0, C_D8B8E0, C_D8B8FF, C_D9485F, C_D9534F, C_D9644A, C_D98E4A, C_D9921F, C_D99A2B, C_D99A3E, C_D9A03A, C_D9A441, C_D9B8AA, C_D9CBB0, C_D9EAF7, C_D9ECF6, C_DBE5FA, C_DCE5DA, C_DCECEE, C_DDE8F3, C_DFE5E3, C_DFE8EC, C_E0457B, C_E05297, C_E06C75, C_E07A4A, C_E07A6A, C_E07A8F, C_E08A2B, C_E08A7A, C_E0915E, C_E0A24A, C_E0A43A, C_E0A78C, C_E0A8FF, C_E0B0E0, C_E0B0F0, C_E0B23C, C_E0B65C, C_E0B8D8, C_E0B8F0, C_E0C48A, C_E2552C, C_E2574C, C_E2735C, C_E2913A, C_E2A03F, C_E36414, C_E39A86, C_E3A23B, C_E3A33A, C_E3E9EF, C_E3EEF8, C_E4572E, C_E4E9F0, C_E4EBE6, C_E53E3E, C_E58A62, C_E5EEF6, C_E63946, C_E6789A, C_E6B43C, C_E6EAEE, C_E6EFE9, C_E7E6E6, C_E7ECF2, C_E8492A, C_E86A5C, C_E89A8C, C_E8A13A, C_E8A33D, C_E8A54A, C_E8A84A, C_E8B04A, C_E8B866, C_E8C870, C_E8D07A, C_E8EEF4, C_E8EFE3, C_E94F64, C_E98A8A, C_E98AFF, C_E9C46A, C_E9E4DA, C_E9ECEF, C_E9EDF3, C_E9EEF3, C_EADFCB, C_EADFCD, C_EAEEE0, C_EAF6F7, C_EBEDEE, C_ECEEF0, C_ECEEF2, C_ECEEFA, C_ED7D31, C_EDAE49, C_EDF0F5, C_EDF1F5, C_EDF2EA, C_EEEEF6, C_EEF0FF, C_EEF1F2, C_EEF1F8, C_EEF2EC, C_EEF2F4, C_EEF3F8, C_EEF3FC, C_EEF5DC, C_EEF7F6, C_EF8A3A, C_EFD8CC, C_EFD9C6, C_EFE7EA, C_EFE8DC, C_EFE9DF, C_EFE9F6, C_EFEBE8, C_EFEFF2, C_F05A7E, C_F06A4A, C_F07B4F, C_F07C3C, C_F07F6A, C_F08D7E, C_F0A080, C_F0A481, C_F0A530, C_F0A85A, C_F0B44A, C_F0B866, C_F0C070, C_F0D080, C_F0D3C4, C_F0EBE2, C_F0EEEB, C_F0F0EF, C_F0F0F0, C_F0F4F8, C_F0F4FC, C_F1DFDD, C_F1ECE4, C_F1EEF6, C_F1F5EE, C_F1F6F1, C_F28F3B, C_F28F9C, C_F2919A, C_F29E4C, C_F2A541, C_F2A65A, C_F2A900, C_F2A93B, C_F2B84B, C_F2B880, C_F2C14E, C_F2C46D, C_F2C879, C_F2E9E6, C_F2EBE8, C_F2ECE4, C_F2F0EC, C_F2F0F5, C_F2F2F2, C_F2F5EF, C_F2F7FC, C_F2F8FD, C_F3A712, C_F3DCDC, C_F3E3E2, C_F3E9DA, C_F3EBE4, C_F3EFE7, C_F3F0FF, C_F3F3E6, C_F4A259, C_F4A261, C_F4D03F, C_F4E8DC, C_F4F1FA, C_F4F6F8, C_F5B971, C_F5C46B, C_F5F0F8, C_F5F3EE, C_F6AA1C, C_F6AD55, C_F6C35C, C_F6C453, C_F6EAF1, C_F6F7F3, C_F6FBFB, C_F6FCF9, C_F7B32B, C_F7B538, C_F7E4D8, C_F7E6CC, C_F7E8E6, C_F7EDE6, C_F7F1E6, C_F7F3E8, C_F7F9FA, C_F7F9FC, C_F7FBFD, C_F8ECE6, C_F8ECEF, C_F8F6F1, C_F8FAF8, C_F8FAFC, C_F9A03F, C_F9FAFB, C_FAFCF7, C_FBE7DF, C_FBEEE6, C_FBF1D6, C_FBF6EE, C_FBF8F2, C_FBF8F5, C_FBFAF4, C_FBFCFD, C_FBFDF5, C_FBFDFB, C_FBFDFF, C_FCF1EB, C_FCF3EA, C_FCF6F5, C_FCFAFF, C_FDE8E0, C_FDF3F2, C_FDFBF7, C_FDFCFF, C_FDFDFC, C_FF5C8A, C_FF6A3D, C_FF6B6B, C_FF6FA0, C_FF6FA5, C_FF7A45, C_FF7A8A, C_FF7B54, C_FF7F50, C_FF8A3D, C_FF8A7A, C_FF8A8A, C_FF8A9A, C_FF8C69, C_FF8C6B, C_FF8F9A, C_FF8FB1, C_FF9AC5, C_FFA0B8, C_FFB259, C_FFB27A, C_FFB36B, C_FFB86B, C_FFC000, C_FFC04D, C_FFC23D, C_FFC56B, C_FFC76B, C_FFC86B, C_FFC93C, C_FFD166, C_FFD56B, C_FFE08A, C_FFF8F2, C_FFF9F6, C_FFFAF2, C_FFFAF5, C_FFFAF7, C_FFFAFC, C_FFFBF8, C_FFFCF9, C_FFFCFA, C_FFFDF6, C_FFFDF8, C_FFFDFB, C_FFFFF9, C_FFFFFF } from '../tokens/colors.js';

const v = (name, colors, more = {}) => ({
  name,
  colors: schemeFrom(colors),
  ...more,
});

// Placeholder changes shared by several designs.
const titleSlideLeft = (g, box, sub, size = 5400, subColor = "tx2") => [
  {
    type: "ctrTitle",
    box: g.box(...box),
    anchor: "b",
    lstStyle: levelStyle("l", size),
  },
  {
    type: "subTitle",
    box: g.box(...sub),
    anchor: "t",
    lstStyle: plainLevels("l", [2000, 1800, 1600, 1400, 1400], subColor),
  },
];
const titleSlideCentered = (g, box, sub, size = 5400, subColor) => [
  {
    type: "ctrTitle",
    box: g.box(...box),
    anchor: "b",
    lstStyle: levelStyle("ctr", size),
  },
  {
    type: "subTitle",
    box: g.box(...sub),
    anchor: "t",
    lstStyle: plainLevels("ctr", [2000, 1800, 1600, 1400, 1400], subColor),
  },
];
const sectionAt = (g, title, body, size = 4800, algn = "l", bodyColor) => [
  {
    type: "title",
    box: g.box(...title),
    anchor: "b",
    lstStyle: levelStyle(algn, size),
  },
  {
    type: "body",
    box: g.box(...body),
    anchor: "t",
    lstStyle: plainLevels(algn, [2000, 1800, 1600, 1400, 1400], bodyColor),
  },
];
// A circle `d` wide (fraction of the slide width) at x, y.
const circle = (g, x, y, d, fill, more) =>
  ellipse(x, y, d, d * g.aspect, fill, more);

const legacy = (id, name, variants) => ({
  id,
  name,
  legacy: true,
  fonts: ["Arial", "Arial"],
  effects: "flat",
  title: { size: 4400, bold: true },
  body: { bullet: "•", color: "tx2" },
  variants,
});

export const CATALOG = [
  {
    id: "paper",
    name: "Paper",
    fonts: ["Arial", "Arial"],
    effects: "soft",
    title: { size: 4400 },
    body: { bullet: "•" },
    variants: [
      v(
        "Paper",
        "#000000 " + C_FFFFFF + " " + C_44546A + " " + C_E7E6E6 + " " + C_4472C4 + " " + C_ED7D31 + " " + C_A5A5A5 + " " + C_FFC000 + " " + C_5B9BD5 + " " + C_70AD47 + " " + C_0563C1 + " " + C_954F72,
      ),
      v(
        "Paper Warm",
        C_2B2622 + " " + C_FFFDF8 + " " + C_5C5248 + " " + C_EFE9DF + " " + C_B0573A + " " + C_D9A441 + " " + C_6B8E6B + " " + C_7D6BA6 + " " + C_3F7F9C + " " + C_C76F8F + " " + C_8F3D24 + " " + C_6D4F7B,
      ),
      v(
        "Paper Cool",
        C_1C2833 + " " + C_F8FAFC + " " + C_4A5D70 + " " + C_E3E9EF + " " + C_2F6FB0 + " " + C_2EA39B + " " + C_E2A03F + " " + C_C8504E + " " + C_6C63B5 + " " + C_7A8A99 + " " + C_2F6FB0 + " " + C_6C63B5,
      ),
      v(
        "Paper Ink",
        C_1E1F22 + " " + C_F2F2F2 + " " + C_34363B + " " + C_B7BAC0 + " " + C_6EA8FE + " " + C_F6C35C + " " + C_7DD3A8 + " " + C_F08D7E + " " + C_C3A6F7 + " " + C_8FC9E8 + " " + C_8AB8FF + " " + C_C9B0F5,
        { dark: true },
      ),
    ],
  },
  legacy("studio", "Studio", [
    v(
      "Studio",
      "#202420 " + C_F5F3EE + " " + C_62685E + " " + C_DCE5DA + " " + C_315C48 + " " + C_C9873B + " " + C_6D8F7A + " " + C_A8553D + " " + C_4F6F8F + " " + C_8A7F4E + " " + C_2F6F8F + " " + C_6D5A7E,
    ),
    v(
      "Studio Sand",
      C_2A241C + " " + C_F7F1E6 + " " + C_6E6252 + " " + C_EADFCB + " " + C_8A6A2F + " " + C_3F6B5A + " " + C_B5653F + " " + C_5E6F8F + " " + C_A08A4E + " " + C_7A5A6E + " " + C_6B5222 + " " + C_5A4A6A,
    ),
    v(
      "Studio Fern",
      C_1B2A22 + " " + C_F1F6F1 + " " + C_55665B + " " + C_D5E6D8 + " " + C_2F7A52 + " " + C_D9A03A + " " + C_4A8FA8 + " " + C_B8573F + " " + C_7A6AA8 + " " + C_8A9A4E + " " + C_2F7A52 + " " + C_6A5A98,
    ),
    v(
      "Studio Night",
      C_1A1F1B + " " + C_EEF2EC + " " + C_2D352F + " " + C_B4C0B4 + " " + C_8FC7A4 + " " + C_E8B866 + " " + C_8AB8D0 + " " + C_E39A86 + " " + C_B6A8DC + " " + C_C8C48A + " " + C_9FD4E8 + " " + C_C6B8EC,
      { dark: true },
    ),
  ]),
  legacy("cobalt", "Cobalt", [
    v(
      "Cobalt",
      C_15284B + " " + C_F0F4FC + " #506581 " + C_DBE5FA + " " + C_245CE0 + " " + C_F0A530 + " " + C_16A3A3 + " " + C_7A4FD6 + " " + C_E2574C + " " + C_5F7A99 + " " + C_245CE0 + " " + C_7A4FD6,
    ),
    v(
      "Cobalt Sky",
      C_122A44 + " " + C_F2F8FD + " " + C_4F6B86 + " " + C_D9EAF7 + " " + C_1F7AC2 + " " + C_EF8A3A + " " + C_2AA876 + " " + C_8F5AD0 + " " + C_D84C6A + " " + C_6B8299 + " " + C_1F7AC2 + " " + C_8F5AD0,
    ),
    v(
      "Cobalt Ice",
      C_1B2533 + " " + C_F7F9FC + " " + C_5A6878 + " " + C_E4E9F0 + " " + C_3B66B5 + " " + C_19A5B8 + " " + C_E0B23C + " " + C_B5476B + " " + C_6F58C9 + " " + C_7D8A99 + " " + C_3B66B5 + " " + C_6F58C9,
    ),
    v(
      "Cobalt Deep",
      C_0E1A33 + " " + C_EEF3FC + " " + C_1D2F55 + " " + C_A9BDE6 + " " + C_6F9BFF + " " + C_FFC04D + " " + C_4FD1C5 + " " + C_B49AFF + " " + C_FF8A7A + " " + C_9DB4D6 + " " + C_8FB2FF + " " + C_C2ADFF,
      { dark: true },
    ),
  ]),
  legacy("clay", "Clay", [
    v(
      "Clay",
      C_44251F + " " + C_FCF1EB + " " + C_76594E + " " + C_EFD8CC + " " + C_AD4930 + " " + C_D99A3E + " " + C_6E8B5D + " " + C_8C5A7A + " " + C_4F7A8A + " " + C_B8735C + " " + C_8C3A26 + " " + C_6E4A5E,
    ),
    v(
      "Clay Terracotta",
      C_3D1F18 + " " + C_FBEEE6 + " " + C_7A5144 + " " + C_F0D3C4 + " " + C_C0532F + " " + C_E0A24A + " " + C_5F8A6E + " " + C_7C5C8F + " " + C_42788F + " " + C_A3664F + " " + C_9A3F22 + " " + C_6A4C7C,
    ),
    v(
      "Clay Blush",
      C_3F2526 + " " + C_FDF3F2 + " " + C_7A5A5C + " " + C_F3DCDC + " " + C_B04A5A + " " + C_D98E4A + " " + C_6F8F7A + " " + C_6A64A8 + " " + C_4A8296 + " " + C_B07A5A + " #933848 " + C_5A548F,
    ),
    v(
      "Clay Kiln",
      C_2A1915 + " " + C_F8ECE6 + " " + C_44291F + " " + C_D9B8AA + " " + C_E58A62 + " " + C_F2C46D + " " + C_9CC49A + " " + C_C79AC0 + " " + C_86B8C8 + " " + C_E0A78C + " " + C_F0A481 + " " + C_D4B0CC,
      { dark: true },
    ),
  ]),
  legacy("midnight", "Midnight", [
    v(
      "Midnight",
      C_18222B + " " + C_F1F5EE + " " + C_2C3B45 + " " + C_BCC8CA + " " + C_B9D8A0 + " " + C_F2C879 + " " + C_7FC4D8 + " " + C_E89A8C + " " + C_B6A6E0 + " " + C_8FB3A3 + " " + C_8FD0E8 + " " + C_C9B6F0,
      { dark: true },
    ),
    v(
      "Midnight Teal",
      C_10232A + " " + C_EEF7F6 + " " + C_1F3A42 + " " + C_B2CFCF + " " + C_6FD3C2 + " " + C_F5B971 + " " + C_8FB8F0 + " " + C_F28F9C + " " + C_C4A8F0 + " " + C_A8C890 + " " + C_8EE0F0 + " " + C_D0B8F5,
      { dark: true },
    ),
    v(
      "Midnight Plum",
      C_1F1729 + " " + C_F5F0F8 + " " + C_33264A + " " + C_C8BCD6 + " " + C_D29BF0 + " " + C_F5C46B + " " + C_7FD1C8 + " " + C_F2919A + " " + C_9CB8F0 + " " + C_C8C08A + " " + C_B8A0FF + " " + C_E0B0F0,
      { dark: true },
    ),
    v(
      "Midnight Dawn",
      C_22303A + " " + C_F6F7F3 + " " + C_4D5D68 + " " + C_DFE5E3 + " " + C_3C7A5F + " " + C_C9873B + " " + C_4F7FA3 + " " + C_B5574A + " " + C_7A63A8 + " " + C_8A8A4E + " " + C_3A6F9A + " " + C_6E5A90,
    ),
  ]),
  {
    id: "meridian",
    name: "Meridian",
    fonts: ["Trebuchet MS", "Trebuchet MS"],
    effects: "soft",
    title: { size: 4000 },
    body: { bullet: "▪", bulletColor: "accent1" },
    art: ({ g }) => ({
      master: [rect(0.04, 0.09, 0.006, 0.16, "accent1")],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            rect(0.72, 0, 0.28, 1, "accent1"),
            rect(0.72, 0, 0.012, 1, "accent2"),
          ],
          placeholders: titleSlideLeft(
            g,
            [0.08, 0.16, 0.58, 0.42],
            [0.08, 0.62, 0.58, 0.2],
          ),
        },
        secHead: {
          hideMaster: true,
          background: "accent1",
          colorMap: "dark",
          shapes: [hrule(0.08, 0.7, 0.18, "accent2", 3)],
          placeholders: sectionAt(
            g,
            [0.08, 0.2, 0.84, 0.46],
            [0.08, 0.74, 0.84, 0.16],
          ),
        },
      },
    }),
    variants: [
      v(
        "Meridian",
        C_1F2A36 + " " + C_FFFFFF + " " + C_44546A + " " + C_E9EEF3 + " " + C_1F5F7A + " " + C_F2A541 + " " + C_4AA37D + " " + C_C8553D + " " + C_6C5B9E + " " + C_2E4057 + " " + C_1F6F8B + " " + C_6C5B9E,
      ),
      v(
        "Meridian Dusk",
        C_2B2330 + " " + C_FBF8F5 + " " + C_5D4E60 + " " + C_EFE7EA + " " + C_6A3D6E + " " + C_E8A13A + " " + C_3F8F8A + " " + C_C45A4A + " " + C_4A6FA5 + " " + C_8C7A5B + " " + C_6A3D6E + " " + C_4A6FA5,
      ),
      v(
        "Meridian Coast",
        C_14303A + " " + C_F6FBFB + " " + C_3D6370 + " " + C_DCECEE + " " + C_0F6B75 + " " + C_F07B4F + " " + C_E6B43C + " " + C_5B7FBF + " " + C_8A5BA8 + " " + C_4C9A6A + " " + C_0F6B75 + " " + C_8A5BA8,
      ),
      v(
        "Meridian Night",
        C_121B24 + " " + C_F0F4F8 + " " + C_1F2C39 + " " + C_A9B8C6 + " " + C_3F8FB0 + " " + C_F2A541 + " " + C_5FBF8F + " " + C_E2735C + " " + C_9A8AD0 + " " + C_7AA0C0 + " " + C_6FC0E0 + " " + C_B8A8F0,
        { dark: true },
      ),
    ],
  },
  {
    id: "atlas",
    name: "Atlas",
    fonts: ["Raleway", "Raleway"],
    fontName: "Raleway",
    effects: "flat",
    title: { size: 3600, bold: true, caps: true, spacing: 150 },
    body: { bullet: "—", bulletColor: "accent1" },
    art: ({ g }) => ({
      master: [
        rect(0, 0, 1, 0.03, "accent1"),
        rect(0, 0.03, 1, 0.006, "accent2"),
      ],
      layouts: {
        title: {
          hideMaster: true,
          background: "accent1",
          colorMap: "dark",
          shapes: [hrule(0.42, 0.56, 0.16, "tx1", 2)],
          placeholders: titleSlideCentered(
            g,
            [0.1, 0.16, 0.8, 0.37],
            [0.1, 0.6, 0.8, 0.18],
            4800,
          ),
        },
        secHead: {
          shapes: [rect(0.07, 0.3, 0.01, 0.36, "accent2")],
          placeholders: sectionAt(
            g,
            [0.1, 0.26, 0.8, 0.4],
            [0.1, 0.68, 0.8, 0.2],
            4400,
          ),
        },
      },
    }),
    variants: [
      v(
        "Atlas",
        C_1D2433 + " " + C_FFFFFF + " " + C_4B5468 + " " + C_EDF0F5 + " " + C_2D4A8A + " " + C_E0A43A + " " + C_3F9E8F + " " + C_C2504F + " " + C_7A5EA8 + " " + C_5A7389 + " " + C_2D4A8A + " " + C_7A5EA8,
      ),
      v(
        "Atlas Rust",
        C_2A201C + " " + C_FFFCF9 + " " + C_6A574D + " " + C_F3EBE4 + " " + C_8A3B22 + " " + C_D9A441 + " " + C_46807A + " " + C_5B6AA8 + " " + C_A8576E + " " + C_8F8A5A + " " + C_8A3B22 + " " + C_5B6AA8,
      ),
      v(
        "Atlas Pine",
        C_17271F + " " + C_FBFDFB + " " + C_4C6155 + " " + C_E6EFE9 + " " + C_1F5C45 + " " + C_E3A23B + " " + C_3E7FAE + " " + C_B5543F + " " + C_8A6AA0 + " " + C_6F8F5A + " " + C_1F5C45 + " " + C_8A6AA0,
      ),
      v(
        "Atlas Graphite",
        C_15171C + " " + C_ECEEF2 + " " + C_23262E + " " + C_A9AFBB + " " + C_5F86D6 + " " + C_F0B44A + " " + C_4FC0AD + " " + C_E07A6A + " " + C_AB92E0 + " " + C_8AA0B8 + " " + C_86A8EF + " " + C_C2AEF0,
        { dark: true },
      ),
    ],
  },
  {
    id: "gallery",
    name: "Gallery",
    fonts: ["Playfair Display", "Georgia"],
    effects: "flat",
    title: { size: 4400 },
    body: { bullet: "·", bulletColor: "accent1", bulletFont: "Georgia" },
    art: ({ g }) => ({
      master: [
        hrule(0.06875, 0.04, 0.8625, "tx1", 0.75),
        hrule(0.06875, 0.048, 0.8625, "tx1", 0.75),
        hrule(0.06875, 0.915, 0.8625, "tx2/alpha=60000", 0.5),
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            rect(0.04, 0.06, 0.92, 0.88, null, {
              line: { color: "accent1", width: 1 },
            }),
            rect(0.05, 0.078, 0.9, 0.844, null, {
              line: { color: "accent1/alpha=50000", width: 0.5 },
            }),
            hrule(0.45, 0.555, 0.1, "accent1", 1.5),
          ],
          placeholders: titleSlideCentered(
            g,
            [0.12, 0.17, 0.76, 0.36],
            [0.12, 0.6, 0.76, 0.18],
            5400,
            "tx2",
          ),
        },
        secHead: {
          shapes: [hrule(0.07, 0.69, 0.08, "accent1", 1.5)],
        },
      },
    }),
    variants: [
      v(
        "Gallery",
        "#262321 " + C_FBF8F2 + " " + C_6B625A + " " + C_EFE8DC + " " + C_8C3B2E + " " + C_B38A3E + " " + C_4F6E5A + " " + C_3E5A7A + " " + C_7A4F6E + " " + C_8A7A5A + " " + C_8C3B2E + " " + C_4F5A7A,
      ),
      v(
        "Gallery Linen",
        C_2C2A27 + " " + C_F8F6F1 + " " + C_6E6A63 + " " + C_E9E4DA + " " + C_4A5A73 + " " + C_A8763E + " " + C_6E7F55 + " " + C_8F4B4B + " " + C_6A5D85 + " " + C_8A8576 + " " + C_4A5A73 + " " + C_6A5D85,
      ),
      v(
        "Gallery Rose",
        C_2F2427 + " " + C_FCF6F5 + " " + C_73595F + " " + C_F3E3E2 + " " + C_9B4A5D + " " + C_C08A4B + " " + C_577A6A + " " + C_4D628A + " " + C_8A6FA0 + " " + C_A08A7A + " " + C_9B4A5D + " " + C_4D628A,
      ),
      v(
        "Gallery Noir",
        "#141414 " + C_F3EFE7 + " #262422 " + C_BDB5A8 + " " + C_D4B170 + " " + C_C97B63 + " " + C_8FB59A + " " + C_8AA6C8 + " " + C_B99AC6 + " " + C_D9CBB0 + " " + C_E0C48A + " " + C_C9AED4,
        { dark: true },
      ),
    ],
  },
  {
    id: "signal",
    name: "Signal",
    fonts: ["Trebuchet MS", "Arial"],
    effects: "lifted",
    title: { size: 4000, bold: true },
    body: { bullet: "›", bulletColor: "accent1", bulletFont: "Arial" },
    art: ({ g }) => ({
      master: [
        poly(
          [
            [0.45, 0],
            [1, 0],
            [0.55, 1],
            [0, 1],
          ],
          "accent1",
          [0.88, 0.8, 0.12, 0.2],
        ),
        poly(
          [
            [0.45, 0],
            [1, 0],
            [0.55, 1],
            [0, 1],
          ],
          "accent2",
          [0.845, 0.8, 0.05, 0.2],
        ),
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            poly(
              [
                [0.4, 0],
                [1, 0],
                [0.6, 1],
                [0, 1],
              ],
              "accent1",
              [0.6, 0, 0.4, 1],
            ),
            poly(
              [
                [0.4, 0],
                [1, 0],
                [0.6, 1],
                [0, 1],
              ],
              "accent2",
              [0.53, 0, 0.12, 1],
            ),
            poly(
              [
                [0.4, 0],
                [1, 0],
                [0.6, 1],
                [0, 1],
              ],
              "accent1/alpha=40000",
              [0.49, 0, 0.06, 1],
            ),
          ],
          placeholders: titleSlideLeft(
            g,
            [0.07, 0.18, 0.52, 0.42],
            [0.07, 0.63, 0.48, 0.2],
            5400,
          ),
        },
        secHead: {
          hideMaster: true,
          shapes: [
            poly(
              [
                [0.4, 0],
                [1, 0],
                [0.6, 1],
                [0, 1],
              ],
              "accent1",
              [0.78, 0, 0.22, 1],
            ),
          ],
          placeholders: sectionAt(
            g,
            [0.07, 0.22, 0.66, 0.44],
            [0.07, 0.69, 0.66, 0.2],
          ),
        },
      },
    }),
    variants: [
      v(
        "Signal",
        "#101418 " + C_F4F6F8 + " " + C_1C232B + " " + C_A9B4BF + " " + C_FF6A3D + " " + C_FFC93C + " " + C_3EC1D3 + " " + C_9B7BEA + " " + C_6BE38C + " " + C_FF8FB1 + " " + C_5FD3FF + " " + C_B9A2FF,
        { dark: true },
      ),
      v(
        "Signal Lime",
        "#121512 " + C_F2F5EF + " " + C_1F251F + " " + C_B0BBA9 + " " + C_B6E33D + " " + C_FF7A45 + " " + C_3FC6C6 + " " + C_C58CF0 + " " + C_F4D03F + " " + C_7AA7FF + " " + C_8FE0FF + " " + C_D0A8FF,
        { dark: true },
      ),
      v(
        "Signal Day",
        C_161B22 + " " + C_FFFFFF + " " + C_4A5562 + " " + C_EDF1F5 + " " + C_E8492A + " " + C_F2A900 + " " + C_1A9BB0 + " " + C_6E4FD0 + " " + C_2E9E5B + " " + C_D6457D + " " + C_1A7BC0 + " " + C_6E4FD0,
      ),
      v(
        "Signal Violet",
        C_15111F + " " + C_F4F1FA + " " + C_241D33 + " " + C_B8AED0 + " " + C_A274FF + " " + C_FF6FA0 + " " + C_39D0C0 + " " + C_FFC04D + " " + C_6FA8FF + " " + C_8AE07A + " " + C_9DC0FF + " " + C_D4B4FF,
        { dark: true },
      ),
    ],
  },
  {
    id: "lagoon",
    name: "Lagoon",
    fonts: ["Tahoma", "Verdana"],
    effects: "soft",
    title: { size: 4000 },
    body: {
      bullet: "•",
      bulletColor: "accent1",
      sizes: [2200, 2000, 1800, 1600, 1600],
    },
    art: ({ g }) => {
      const wave = (fill, box, lift = 0) => ({
        x: box[0],
        y: box[1],
        w: box[2],
        h: box[3],
        fill,
        path: [
          ["M", 0, 0.5 - lift],
          ["C", 0.22, 0.05, 0.48, 0.95, 0.74, 0.42],
          ["C", 0.86, 0.18, 0.95, 0.22, 1, 0.3],
          ["L", 1, 1],
          ["L", 0, 1],
          ["Z"],
        ],
      });
      return {
        background: {
          grad: [
            [0, "bg1"],
            [1, "bg2"],
          ],
          angle: 90,
        },
        master: [
          wave("accent1/alpha=30000", [0, 0.86, 1, 0.14]),
          wave("accent2/alpha=25000", [0, 0.9, 1, 0.1], 0.2),
        ],
        layouts: {
          title: {
            hideMaster: true,
            shapes: [
              wave("accent1/alpha=45000", [0, 0.62, 1, 0.38]),
              wave("accent2/alpha=35000", [0, 0.72, 1, 0.28], 0.15),
              wave("accent1/alpha=60000", [0, 0.84, 1, 0.16], 0.1),
            ],
            placeholders: titleSlideCentered(
              g,
              [0.1, 0.12, 0.8, 0.34],
              [0.1, 0.48, 0.8, 0.14],
              5000,
              "tx2",
            ),
          },
        },
      };
    },
    variants: [
      v(
        "Lagoon",
        C_16323A + " " + C_F6FBFB + " " + C_3C6670 + " " + C_D7EEF0 + " " + C_138A96 + " " + C_41B3A3 + " " + C_F2A65A + " " + C_5B7FC7 + " " + C_E06C75 + " " + C_8E7CC3 + " " + C_138A96 + " " + C_5B7FC7,
      ),
      v(
        "Lagoon Reef",
        C_1D2B38 + " " + C_F7FBFD + " " + C_4A6478 + " " + C_D9ECF6 + " " + C_1C74B8 + " " + C_26B5A6 + " " + C_FF8C69 + " " + C_F2C14E + " " + C_8F6ED5 + " " + C_63A35C + " " + C_1C74B8 + " " + C_8F6ED5,
      ),
      v(
        "Lagoon Mint",
        C_1A2E29 + " " + C_F6FCF9 + " " + C_4A6B60 + " " + C_D6F0E5 + " " + C_1F8A63 + " " + C_5BB5A2 + " " + C_E8A54A + " " + C_4A86C7 + " " + C_C75F7A + " " + C_8A8F4E + " " + C_1F8A63 + " " + C_4A86C7,
      ),
      v(
        "Lagoon Deep",
        C_0B1F27 + " " + C_EAF6F7 + " #133542 " + C_9FC7CF + " " + C_39C3C6 + " " + C_7FE0C3 + " " + C_FFB27A + " " + C_8FB0FF + " " + C_FF8F9A + " " + C_C0A8FF + " " + C_7FE0FF + " " + C_C8B8FF,
        { dark: true },
      ),
    ],
  },
  {
    id: "orbit",
    name: "Orbit",
    fonts: ["Tahoma", "Tahoma"],
    effects: "glow",
    title: { size: 4000 },
    body: { bullet: "●", bulletColor: "accent1", subBullet: "○" },
    art: ({ g }) => ({
      master: [
        circle(g, 0.885, -0.11, 0.17, "accent1/alpha=22000"),
        circle(g, 0.855, -0.16, 0.24, null, {
          line: { color: "accent2/alpha=70000", width: 1.25 },
        }),
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            circle(g, 0.6, 0.06, 0.48, "accent1"),
            circle(g, 0.56, 0.0, 0.56, null, {
              line: { color: "accent2", width: 1.5 },
            }),
            circle(g, 0.88, 0.62, 0.07, "accent2"),
          ],
          placeholders: titleSlideLeft(
            g,
            [0.07, 0.2, 0.5, 0.38],
            [0.07, 0.62, 0.48, 0.2],
            5000,
          ),
        },
        secHead: {
          shapes: [circle(g, 0.78, 0.18, 0.3, "accent1/alpha=20000")],
        },
      },
    }),
    variants: [
      v(
        "Orbit",
        C_1B1F3A + " " + C_FFFFFF + " " + C_4C5378 + " " + C_ECEEFA + " " + C_4B4FD1 + " " + C_00A6A6 + " " + C_FF8A3D + " " + C_E0457B + " " + C_6FBF4E + " " + C_8A8FB5 + " " + C_4B4FD1 + " " + C_E0457B,
      ),
      v(
        "Orbit Sunset",
        C_2D1B2E + " " + C_FFF9F6 + " " + C_6E5470 + " " + C_F7E8E6 + " " + C_D9485F + " " + C_F29E4C + " " + C_4A8FC7 + " " + C_7B5EA8 + " " + C_3FA58F + " " + C_C0A050 + " " + C_D9485F + " " + C_7B5EA8,
      ),
      v(
        "Orbit Space",
        C_0D1024 + " " + C_EEF0FF + " " + C_191D3D + " " + C_A8ACD6 + " " + C_7C80FF + " " + C_3FE0D0 + " " + C_FFB259 + " " + C_FF6FA5 + " " + C_9AE66E + " " + C_B0B6E8 + " " + C_9DA0FF + " " + C_FF9AC5,
        { dark: true },
      ),
      v(
        "Orbit Moss",
        C_1D2A1F + " " + C_FAFCF7 + " " + C_4F6352 + " " + C_E8EFE3 + " " + C_4F8A3A + " " + C_C9A227 + " " + C_3A7FA8 + " " + C_B5573F + " " + C_7F5AA0 + " " + C_6A8F8A + " " + C_4F8A3A + " " + C_7F5AA0,
      ),
    ],
  },
  {
    id: "ledger",
    name: "Ledger",
    fonts: ["Georgia", "Arial"],
    effects: "flat",
    title: { size: 4000 },
    body: {
      bullet: "■",
      bulletColor: "accent1",
      sizes: [2200, 2000, 1800, 1600, 1600],
    },
    art: ({ g }) => ({
      master: [vrule(0.042, 0.08, 0.84, "accent1", 1.5)],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            rect(0, 0, 0.36, 1, "accent1"),
            rect(0.36, 0, 0.008, 1, "accent2"),
          ],
          placeholders: titleSlideLeft(
            g,
            [0.42, 0.18, 0.52, 0.4],
            [0.42, 0.62, 0.52, 0.2],
            4800,
          ),
        },
        secHead: {
          hideMaster: true,
          shapes: [
            rect(0, 0, 0.36, 1, "bg2"),
            rect(0.36, 0, 0.008, 1, "accent1"),
          ],
          placeholders: sectionAt(
            g,
            [0.42, 0.22, 0.52, 0.44],
            [0.42, 0.69, 0.52, 0.2],
            4400,
          ),
        },
      },
    }),
    variants: [
      v(
        "Ledger",
        C_1E2224 + " " + C_FFFFFF + " " + C_4F5A60 + " " + C_EEF1F2 + " " + C_23463F + " " + C_B8862B + " " + C_4D7AA0 + " " + C_A8483C + " " + C_6E5A8F + " " + C_7F8C6A + " " + C_23463F + " " + C_6E5A8F,
      ),
      v(
        "Ledger Navy",
        C_1A2030 + " " + C_FDFDFC + " " + C_4B566E + " " + C_E9EDF3 + " " + C_1F3864 + " " + C_C08B2C + " " + C_3F8A7A + " " + C_A3445A + " " + C_6A5AA0 + " " + C_8A8F99 + " " + C_1F3864 + " " + C_6A5AA0,
      ),
      v(
        "Ledger Burgundy",
        C_2A1D20 + " " + C_FFFDFB + " " + C_6B5257 + " " + C_F2E9E6 + " " + C_6E1F2F + " " + C_B88A3A + " " + C_4A7A6A + " " + C_3F5F8F + " " + C_7A5A8A + " " + C_8F7F6A + " " + C_6E1F2F + " " + C_3F5F8F,
      ),
      v(
        "Ledger Carbon",
        C_16191B + " " + C_EBEDEE + " " + C_262B2E + " " + C_AAB2B7 + " " + C_6FB3A4 + " " + C_E0B65C + " " + C_7FA6D6 + " " + C_E08A7A + " " + C_B4A0D8 + " " + C_B8C08A + " " + C_8FC8F0 + " " + C_C8B4F0,
        { dark: true },
      ),
    ],
  },
  {
    id: "kite",
    name: "Kite",
    fonts: ["Trebuchet MS", "Georgia"],
    effects: "soft",
    title: { size: 4000, bold: true },
    body: {
      bullet: "◆",
      bulletColor: "accent2",
      sizes: [2200, 2000, 1800, 1600, 1600],
    },
    art: ({ g }) => ({
      master: [
        {
          x: 0.9,
          y: 0,
          w: 0.1,
          h: 0.17,
          preset: "rtTriangle",
          flipH: true,
          flipV: true,
          fill: "accent1",
        },
        {
          x: 0.94,
          y: 0,
          w: 0.06,
          h: 0.1,
          preset: "rtTriangle",
          flipH: true,
          flipV: true,
          fill: "accent2",
        },
        {
          x: 0,
          y: 0.88,
          w: 0.05,
          h: 0.12,
          preset: "rtTriangle",
          fill: "accent3/alpha=80000",
        },
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            {
              x: 0.62,
              y: 0,
              w: 0.38,
              h: 0.62,
              preset: "rtTriangle",
              flipH: true,
              flipV: true,
              fill: "accent1",
            },
            {
              x: 0.78,
              y: 0,
              w: 0.22,
              h: 0.36,
              preset: "rtTriangle",
              flipH: true,
              flipV: true,
              fill: "accent2",
            },
            {
              x: 0,
              y: 0.7,
              w: 0.18,
              h: 0.3,
              preset: "rtTriangle",
              fill: "accent3",
            },
          ],
          placeholders: titleSlideLeft(
            g,
            [0.08, 0.26, 0.6, 0.34],
            [0.08, 0.63, 0.56, 0.16],
            5000,
          ),
        },
      },
    }),
    variants: [
      v(
        "Kite",
        "#232323 " + C_FFFFFF + " #555555 " + C_F0F0EF + " " + C_E4572E + " " + C_29335C + " " + C_F3A712 + " " + C_669BBC + " " + C_A8C686 + " " + C_8C5383 + " " + C_29335C + " " + C_8C5383,
      ),
      v(
        "Kite Harbor",
        C_1C2533 + " " + C_FBFCFD + " " + C_4E5D73 + " " + C_E7ECF2 + " " + C_2A6F97 + " " + C_F28F3B + " " + C_C8553D + " " + C_5C946E + " " + C_F6C453 + " " + C_6A4C93 + " " + C_2A6F97 + " " + C_6A4C93,
      ),
      v(
        "Kite Candy",
        C_2A2230 + " " + C_FFFAFC + " " + C_6A5A70 + " " + C_F6EAF1 + " " + C_E05297 + " " + C_3BB4C1 + " " + C_F9A03F + " " + C_7D5BA6 + " " + C_8BC34A + " " + C_3F51B5 + " " + C_3F51B5 + " " + C_7D5BA6,
      ),
      v(
        "Kite Dusk",
        C_1A1A24 + " " + C_F2F0F5 + " " + C_2A2A3A + " " + C_B6B3C4 + " " + C_FF7B54 + " " + C_FFD56B + " " + C_7FB8FF + " " + C_B7E07A + " " + C_E98AFF + " " + C_8AD9D2 + " " + C_9CC6FF + " " + C_E0A8FF,
        { dark: true },
      ),
    ],
  },
  {
    id: "prism",
    name: "Prism",
    fonts: ["Raleway", "Verdana"],
    effects: "lifted",
    title: { size: 3800, bold: true },
    body: {
      bullet: "▸",
      bulletColor: "accent1",
      bulletFont: "Arial",
      sizes: [2000, 1800, 1600, 1400, 1400],
    },
    art: ({ g }) => ({
      master: [
        rect(0, 0.958, 0.4, 0.042, "accent1"),
        rect(0.4, 0.958, 0.3, 0.042, "accent2"),
        rect(0.7, 0.958, 0.3, 0.042, "accent3"),
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            poly(
              [
                [0.55, 0],
                [0.75, 0],
                [0.45, 1],
                [0.25, 1],
              ],
              "accent1",
              [0.5, 0, 0.5, 1],
            ),
            poly(
              [
                [0.75, 0],
                [0.9, 0],
                [0.6, 1],
                [0.45, 1],
              ],
              "accent2",
              [0.5, 0, 0.5, 1],
            ),
            poly(
              [
                [0.9, 0],
                [1, 0],
                [1, 0.25],
                [0.75, 1],
                [0.6, 1],
              ],
              "accent3",
              [0.5, 0, 0.5, 1],
            ),
          ],
          placeholders: titleSlideLeft(
            g,
            [0.07, 0.2, 0.55, 0.4],
            [0.07, 0.63, 0.5, 0.18],
            4800,
          ),
        },
        secHead: {
          shapes: [
            poly(
              [
                [0.3, 0],
                [1, 0],
                [0.7, 1],
                [0, 1],
              ],
              "accent1/alpha=85000",
              [0.86, 0.2, 0.14, 0.5],
            ),
          ],
        },
      },
    }),
    variants: [
      v(
        "Prism",
        C_1F1F2E + " " + C_FFFFFF + " #545470 " + C_EEEEF6 + " " + C_5B3CC4 + " " + C_E94F64 + " " + C_F7B538 + " " + C_20A39E + " " + C_3D7DD8 + " " + C_8F8FA8 + " " + C_3D7DD8 + " " + C_5B3CC4,
      ),
      v(
        "Prism Citrus",
        C_26261F + " " + C_FFFFF9 + " " + C_62624F + " " + C_F3F3E6 + " " + C_E36414 + " " + C_F6AA1C + " " + C_3A8A3E + " " + C_0F7C8C + " " + C_9A031E + " " + C_6A6A50 + " " + C_0F7C8C + " " + C_9A031E,
      ),
      v(
        "Prism Ocean",
        C_172A3A + " " + C_FBFDFF + " " + C_4A6278 + " " + C_E5EEF6 + " " + C_0B6E99 + " " + C_00A6A6 + " " + C_F4A259 + " " + C_5D6DBD + " " + C_BC4B51 + " " + C_7D8EA0 + " " + C_0B6E99 + " " + C_5D6DBD,
      ),
      v(
        "Prism Neon",
        C_120F1E + " " + C_F3F0FF + " " + C_221C38 + " " + C_B2A8D6 + " " + C_8F6BFF + " " + C_FF5C8A + " " + C_FFD166 + " " + C_2EE6C9 + " " + C_4CC9FF + " " + C_C2B8E8 + " " + C_7FD6FF + " " + C_C6B2FF,
        { dark: true },
      ),
    ],
  },
  {
    id: "harbor",
    name: "Harbor",
    fonts: ["Georgia", "Verdana"],
    effects: "soft",
    title: { size: 3800 },
    body: {
      bullet: "•",
      bulletColor: "accent1",
      sizes: [2000, 1800, 1600, 1400, 1400],
    },
    art: ({ g }) => ({
      master: [
        rect(0, 0, 1, 0.012, "accent1"),
        hrule(0.06875, 0.262, 0.1, "accent2", 3),
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            rect(0, 0.3, 1, 0.38, "accent1"),
            rect(0, 0.68, 1, 0.012, "accent2"),
          ],
          placeholders: [
            {
              type: "ctrTitle",
              box: g.box(0.08, 0.32, 0.84, 0.34),
              anchor: "ctr",
              lstStyle: levelStyle("l", 5000, "lt1"),
            },
            {
              type: "subTitle",
              box: g.box(0.08, 0.72, 0.84, 0.16),
              anchor: "t",
              lstStyle: plainLevels("l", [2000, 1800, 1600, 1400, 1400], "tx2"),
            },
          ],
        },
        secHead: {
          shapes: [rect(0, 0.62, 1, 0.012, "accent1")],
        },
      },
    }),
    variants: [
      v(
        "Harbor",
        C_1B2A3A + " " + C_FFFFFF + " " + C_4B5F73 + " " + C_E8EEF4 + " " + C_1D3F63 + " " + C_E2913A + " " + C_3F8F8A + " " + C_B5473D + " " + C_6B5FA3 + " " + C_7A8A99 + " " + C_1D5F9A + " " + C_6B5FA3,
      ),
      v(
        "Harbor Fog",
        C_25303A + " " + C_F9FAFB + " " + C_5A6773 + " " + C_E6EAEE + " " + C_3E5A6E + " " + C_C98F4A + " " + C_5D8A6E + " " + C_A65555 + " " + C_6D6A9C + " " + C_8A939C + " " + C_3E6A8E + " " + C_6D6A9C,
      ),
      v(
        "Harbor Brick",
        C_2A2220 + " " + C_FFFCFA + " " + C_6A5A55 + " " + C_F2EBE8 + " " + C_7A2E22 + " " + C_3F6F8F + " " + C_D9A441 + " " + C_4F7A5A + " " + C_7A5A8F + " " + C_8A7A70 + " " + C_3F6F8F + " " + C_7A5A8F,
      ),
      v(
        "Harbor Lights",
        C_0F1A26 + " " + C_EEF3F8 + " " + C_1A2B3D + " " + C_A5B6C8 + " " + C_F0A85A + " " + C_5FB3D6 + " " + C_7FD1A8 + " " + C_E98A8A + " " + C_B4A6E8 + " " + C_C8C8A0 + " " + C_8CCAF0 + " " + C_C8B8F5,
        { dark: true },
      ),
    ],
  },
  {
    id: "ember",
    name: "Ember",
    fonts: ["Palatino", "Arial"],
    effects: "glow",
    title: { size: 4200 },
    body: { bullet: "•", bulletColor: "accent1" },
    art: ({ g }) => ({
      background: {
        grad: [
          [0, "bg2"],
          [1, "bg1"],
        ],
        path: "circle",
        focus: [0.3, 0.25],
      },
      master: [
        circle(g, -0.1, 0.58, 0.32, "accent1/alpha=16000"),
        hrule(0.06875, 0.262, 0.06, "accent1", 2.5),
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            circle(g, 0.58, 0.08, 0.5, "accent1/alpha=20000"),
            circle(g, 0.68, 0.24, 0.26, "accent2/alpha=30000"),
            hrule(0.08, 0.58, 0.1, "accent1", 2.5),
          ],
          placeholders: titleSlideLeft(
            g,
            [0.08, 0.2, 0.6, 0.36],
            [0.08, 0.62, 0.55, 0.18],
            5400,
          ),
        },
      },
    }),
    variants: [
      v(
        "Ember",
        C_1A1210 + " " + C_F7EDE6 + " " + C_3A2620 + " " + C_CDB4A8 + " " + C_F07C3C + " " + C_FFC56B + " " + C_D9534F + " " + C_8FB6C8 + " " + C_C79AD0 + " " + C_A3C48A + " " + C_FFB27A + " " + C_E0B0E0,
        { dark: true },
      ),
      v(
        "Ember Rose",
        C_1D1016 + " " + C_F8ECEF + " " + C_3A2230 + " " + C_D0B2BE + " " + C_F05A7E + " " + C_FFB36B + " " + C_B98CF0 + " " + C_7FC8C0 + " " + C_F0D080 + " " + C_9AB0E0 + " " + C_FFA0B8 + " " + C_C8A8FF,
        { dark: true },
      ),
      v(
        "Ember Ash",
        C_1B1B1D + " " + C_F0EEEB + " " + C_33302E + " " + C_C2BBB3 + " " + C_E8A33D + " " + C_D9644A + " " + C_86B3A0 + " " + C_8EA2D0 + " " + C_C5A0C8 + " " + C_B8B08A + " " + C_F0C070 + " " + C_D0B0D8,
        { dark: true },
      ),
      v(
        "Ember Daylight",
        C_2A1A14 + " " + C_FFF8F2 + " " + C_6E5044 + " " + C_F7E4D8 + " " + C_C24E1B + " " + C_E3A33A + " " + C_7A3F5E + " " + C_3F7F8F + " " + C_5F8A3F + " " + C_8A6A5A + " " + C_A2401A + " " + C_7A3F5E,
      ),
    ],
  },
  {
    id: "grove",
    name: "Grove",
    fonts: ["Garamond", "Trebuchet MS"],
    effects: "soft",
    title: { size: 4400 },
    body: {
      bullet: "❧",
      bulletColor: "accent1",
      bulletFont: "Georgia",
      subBullet: "•",
    },
    art: ({ g }) => {
      const leaf = (x, y, w, fill, rot) => ({
        x,
        y,
        w,
        h: w * g.aspect * 0.55,
        fill,
        rot,
        path: [
          ["M", 0, 0.5],
          ["C", 0.3, -0.1, 0.7, -0.1, 1, 0.5],
          ["C", 0.7, 1.1, 0.3, 1.1, 0, 0.5],
          ["Z"],
        ],
      });
      return {
        master: [
          leaf(0.88, 0.84, 0.12, "accent1/alpha=55000", -35),
          leaf(0.92, 0.76, 0.09, "accent2/alpha=55000", -70),
          leaf(0.83, 0.9, 0.08, "accent3/alpha=50000", -5),
        ],
        layouts: {
          title: {
            hideMaster: true,
            shapes: [
              leaf(0.66, 0.5, 0.3, "accent1/alpha=70000", -35),
              leaf(0.78, 0.3, 0.22, "accent2/alpha=65000", -70),
              leaf(0.6, 0.72, 0.2, "accent3/alpha=60000", 0),
              leaf(0.86, 0.66, 0.16, "accent1/alpha=40000", -110),
            ],
            placeholders: titleSlideLeft(
              g,
              [0.08, 0.16, 0.6, 0.4],
              [0.08, 0.6, 0.5, 0.18],
              5400,
            ),
          },
        },
      };
    },
    variants: [
      v(
        "Grove",
        C_1F2A1F + " " + C_FBFAF4 + " " + C_4E5E4A + " " + C_EAEEE0 + " " + C_3F7A3A + " " + C_A3B545 + " " + C_C98B2E + " " + C_5D8AA8 + " " + C_8A5A7A + " " + C_6E6A4A + " " + C_3F7A3A + " " + C_8A5A7A,
      ),
      v(
        "Grove Autumn",
        C_2B2219 + " " + C_FFFAF2 + " " + C_6A5A48 + " " + C_F3E9DA + " " + C_B5541F + " " + C_D99A2B + " " + C_6F8A3A + " " + C_8A3F3F + " " + C_5A6F8A + " " + C_8A7A5A + " " + C_8A3F1F + " " + C_5A6F8A,
      ),
      v(
        "Grove Sage",
        C_232A26 + " " + C_F8FAF8 + " " + C_56645C + " " + C_E4EBE6 + " " + C_5B8A6E + " " + C_9AAB6A + " " + C_C4A265 + " " + C_6A8AA0 + " " + C_A27A8A + " " + C_7A8A7A + " " + C_4A7A5E + " " + C_7A6A8A,
      ),
      v(
        "Grove Night",
        C_111A14 + " " + C_EDF2EA + " " + C_1D2B21 + " " + C_A7BBA5 + " " + C_8FD08A + " " + C_D6E07A + " " + C_F0B866 + " " + C_8AC0E0 + " " + C_D0A0C8 + " " + C_B8C0A0 + " " + C_A0E0B0 + " " + C_D8B8E0,
        { dark: true },
      ),
    ],
  },
  {
    id: "blueprint",
    name: "Blueprint",
    fonts: ["Courier New", "Verdana"],
    effects: "outline",
    title: { size: 3600, bold: true },
    body: {
      bullet: "+",
      bulletColor: "accent1",
      bulletFont: "Courier New",
      sizes: [2000, 1800, 1600, 1400, 1400],
    },
    background: { pattern: "smGrid", fg: "bg2", bg: "bg1" },
    art: () => ({
      master: [
        rect(0.03, 0.045, 0.94, 0.91, null, {
          line: { color: "tx2", width: 0.75, dash: "dash" },
        }),
        rect(0.03, 0.045, 0.03, 0.006, "accent1"),
        rect(0.94, 0.949, 0.03, 0.006, "accent1"),
      ],
      layouts: {
        title: {
          shapes: [hrule(0.4, 0.517, 0.2, "accent1", 2)],
        },
      },
    }),
    variants: [
      v(
        "Blueprint",
        C_0F2A4A + " " + C_F2F7FC + " " + C_1D4573 + " " + C_9FC3E6 + " " + C_FFD166 + " " + C_7FD8FF + " " + C_FF8C6B + " " + C_9BE39B + " " + C_D0A8FF + " " + C_C8D8E8 + " " + C_7FD8FF + " " + C_D0A8FF,
        { dark: true },
      ),
      v(
        "Blueprint Paper",
        C_1F3550 + " " + C_FBFDFF + " " + C_50677F + " " + C_DDE8F3 + " " + C_1F5FA6 + " " + C_E08A2B + " " + C_2F8F6F + " " + C_B04A4A + " " + C_6A4FA0 + " " + C_6F8296 + " " + C_1F5FA6 + " " + C_6A4FA0,
      ),
      v(
        "Blueprint Slate",
        C_1E252B + " " + C_EEF2F4 + " " + C_2C3740 + " " + C_A8B8C4 + " " + C_F2B84B + " " + C_6EC3E8 + " " + C_F07F6A + " " + C_8FD18F + " " + C_C4A6F0 + " " + C_B0BEC8 + " " + C_8CD0F0 + " " + C_C8B0F0,
        { dark: true },
      ),
      v(
        "Blueprint Red",
        C_3A1518 + " " + C_FCF6F5 + " " + C_7A3A3E + " " + C_F1DFDD + " " + C_B3262E + " " + C_2F5F8F + " " + C_C98A2B + " " + C_3F7F5F + " " + C_6A4F8F + " " + C_8A6E6E + " " + C_2F5F8F + " " + C_6A4F8F,
      ),
    ],
  },
  {
    id: "mosaic",
    name: "Mosaic",
    fonts: ["Verdana", "Tahoma"],
    effects: "flat",
    title: { size: 3600, bold: true },
    body: {
      bullet: "■",
      bulletColor: "accent2",
      sizes: [2000, 1800, 1600, 1400, 1400],
    },
    art: ({ g }) => {
      const tile = 0.03;
      return {
        master: [1, 2, 3, 4, 5, 6].map((n, i) =>
          rect(
            0.69 + i * (tile + 0.008),
            0.05,
            tile,
            tile * g.aspect,
            `accent${n}`,
          ),
        ),
        layouts: {
          title: {
            hideMaster: true,
            shapes: [0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) =>
              rect(
                0.62 + (i % 3) * 0.12,
                0.12 + Math.floor(i / 3) * 0.12 * g.aspect,
                0.1,
                0.1 * g.aspect,
                `accent${(i % 6) + 1}${i % 4 === 3 ? "/alpha=55000" : ""}`,
              ),
            ),
            placeholders: titleSlideLeft(
              g,
              [0.07, 0.2, 0.52, 0.4],
              [0.07, 0.63, 0.5, 0.18],
              4800,
            ),
          },
        },
      };
    },
    variants: [
      v(
        "Mosaic",
        "#202020 " + C_FFFFFF + " #505050 " + C_F0F0F0 + " " + C_E63946 + " " + C_F4A261 + " " + C_E9C46A + " " + C_2A9D8F + " " + C_457B9D + " " + C_8D5BA8 + " " + C_457B9D + " " + C_8D5BA8,
      ),
      v(
        "Mosaic Pastel",
        C_2E2A33 + " " + C_FDFCFF + " " + C_6A6476 + " " + C_F1EEF6 + " " + C_E07A8F + " " + C_F2B880 + " " + C_E8D07A + " " + C_7CC4A8 + " " + C_7AA6D9 + " " + C_B39DDB + " " + C_5A86C0 + " " + C_9A7DC8,
      ),
      v(
        "Mosaic Earth",
        C_2B2620 + " " + C_FDFBF7 + " " + C_6A6155 + " " + C_F0EBE2 + " " + C_A3492F + " " + C_C98C2E + " " + C_8A9A3A + " " + C_3F7A6A + " " + C_3F5F8A + " " + C_7A4F6A + " " + C_3F5F8A + " " + C_7A4F6A,
      ),
      v(
        "Mosaic Night",
        "#161618 " + C_EFEFF2 + " #262629 " + C_B0B0B8 + " " + C_FF6B6B + " " + C_FFB86B + " " + C_FFE08A + " " + C_5FD3B8 + " " + C_6FB0FF + " " + C_C49BFF + " " + C_8CC4FF + " " + C_D0B0FF,
        { dark: true },
      ),
    ],
  },
  {
    id: "sunbeam",
    name: "Sunbeam",
    fonts: ["Trebuchet MS", "Georgia"],
    effects: "soft",
    title: { size: 4000, bold: true },
    body: {
      bullet: "•",
      bulletColor: "accent1",
      sizes: [2200, 2000, 1800, 1600, 1600],
    },
    art: ({ g }) => ({
      master: [
        {
          x: 0.022,
          y: 0.035,
          w: 0.956,
          h: 0.93,
          preset: "roundRect",
          adj: { adj: 3500 },
          fill: null,
          line: { color: "accent1", width: 2 },
        },
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            circle(g, 0.74, -0.2, 0.36, "accent1"),
            circle(g, 0.7, -0.26, 0.46, null, {
              line: { color: "accent1/alpha=60000", width: 2 },
            }),
            circle(g, 0.66, -0.32, 0.56, null, {
              line: { color: "accent2/alpha=50000", width: 1.25 },
            }),
          ],
          placeholders: titleSlideLeft(
            g,
            [0.08, 0.3, 0.62, 0.32],
            [0.08, 0.65, 0.56, 0.16],
            5000,
          ),
        },
      },
    }),
    variants: [
      v(
        "Sunbeam",
        C_2E2410 + " " + C_FFFDF6 + " " + C_6E5E3A + " " + C_FBF1D6 + " " + C_F2A900 + " " + C_E2552C + " " + C_3A8FB7 + " " + C_5C9E3F + " " + C_9A4F9F + " " + C_A08A5A + " " + C_2F7AA0 + " " + C_9A4F9F,
      ),
      v(
        "Sunbeam Coral",
        C_33201C + " " + C_FFFAF7 + " #735048 " + C_FDE8E0 + " " + C_F06A4A + " " + C_F7B32B + " " + C_2E8FA3 + " " + C_6AA84F + " " + C_8E5AA8 + " " + C_A08070 + " " + C_2E7F93 + " " + C_8E5AA8,
      ),
      v(
        "Sunbeam Meadow",
        C_22301A + " " + C_FBFDF5 + " " + C_5A6E46 + " " + C_EEF5DC + " " + C_8FB82A + " " + C_F2A93B + " " + C_3F8FB0 + " " + C_D0573F + " " + C_8A5AA8 + " " + C_7A8A5A + " " + C_2F7F9A + " " + C_8A5AA8,
      ),
      v(
        "Sunbeam Dusk",
        C_1D1A12 + " " + C_F7F3E8 + " " + C_302B1E + " " + C_C8BFA5 + " " + C_FFC23D + " " + C_FF7F50 + " " + C_6FC0E0 + " " + C_9AD07A + " " + C_D8A0E8 + " " + C_D0C090 + " " + C_8FD0F0 + " " + C_E0B8F0,
        { dark: true },
      ),
    ],
  },
  {
    id: "slate",
    name: "Slate",
    fonts: ["Helvetica", "Arial"],
    effects: "lifted",
    title: { size: 4000, bold: true },
    body: {
      bullet: "–",
      bulletColor: "accent1",
      sizes: [2200, 2000, 1800, 1600, 1600],
    },
    art: ({ g }) => ({
      master: [hrule(0.075, 0.244, 0.07, "accent1", 4)],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            rect(0.07, 0.3, 0.008, 0.34, "accent1"),
            rect(0, 0.94, 1, 0.06, "bg2"),
          ],
          placeholders: titleSlideLeft(
            g,
            [0.1, 0.26, 0.8, 0.26],
            [0.1, 0.54, 0.8, 0.14],
            5400,
          ),
        },
        secHead: {
          hideMaster: true,
          shapes: [rect(0.07, 0.36, 0.008, 0.3, "accent1")],
          placeholders: sectionAt(
            g,
            [0.1, 0.24, 0.8, 0.42],
            [0.1, 0.68, 0.8, 0.2],
          ),
        },
      },
    }),
    variants: [
      v(
        "Slate",
        C_1E2124 + " " + C_ECEEF0 + " " + C_2E3236 + " " + C_A8AFB6 + " " + C_4FB0C6 + " " + C_F2B84B + " " + C_E86A5C + " " + C_8BC78B + " " + C_A998E0 + " " + C_C0C8D0 + " " + C_7FD0E8 + " " + C_C0B0F0,
        { dark: true },
      ),
      v(
        "Slate Warm",
        C_24201E + " " + C_EFEBE8 + " " + C_35302D + " " + C_B8AFA8 + " " + C_E07A4A + " " + C_F2C14E + " " + C_6AB0A0 + " " + C_8FA8E0 + " " + C_D08AA8 + " " + C_C8C0B0 + " " + C_F0A080 + " " + C_D0A8C8,
        { dark: true },
      ),
      v(
        "Slate Light",
        C_22262A + " " + C_FFFFFF + " " + C_565D64 + " " + C_E9ECEF + " " + C_2F7F99 + " " + C_D9921F + " " + C_C44536 + " " + C_3F8A4F + " " + C_6F5FB0 + " " + C_7A848E + " " + C_2F7F99 + " " + C_6F5FB0,
      ),
      v(
        "Slate Indigo",
        C_181A2A + " " + C_ECEEFA + " " + C_262A42 + " " + C_A6AAD0 + " " + C_8A9CFF + " " + C_FFC86B + " " + C_6FD8C8 + " " + C_FF8A9A + " " + C_C8A0FF + " " + C_B8C0E0 + " " + C_A0B0FF + " " + C_D8B8FF,
        { dark: true },
      ),
    ],
  },
  {
    id: "fresco",
    name: "Fresco",
    fonts: ["Georgia", "Georgia"],
    fontName: "Georgia",
    effects: "flat",
    title: { size: 4200 },
    body: { bullet: "•", bulletColor: "accent1" },
    background: { pattern: "pct5", fg: "bg2", bg: "bg1" },
    art: ({ g }) => ({
      master: [
        rect(0, 0, 1, 0.055, "accent1"),
        rect(0, 0.055, 1, 0.008, "accent2"),
      ],
      layouts: {
        title: {
          hideMaster: true,
          shapes: [
            rect(0, 0, 1, 0.24, "accent1"),
            rect(0, 0.24, 1, 0.012, "accent2"),
            rect(0, 0.95, 1, 0.05, "accent1"),
          ],
          placeholders: titleSlideCentered(
            g,
            [0.1, 0.3, 0.8, 0.3],
            [0.1, 0.63, 0.8, 0.16],
            5000,
            "tx2",
          ),
        },
      },
    }),
    variants: [
      v(
        "Fresco",
        C_2B2420 + " " + C_FBF6EE + " " + C_6A5A4E + " " + C_EADFCD + " " + C_A8452F + " " + C_5A7F8A + " " + C_C9A03E + " " + C_6A7A4A + " " + C_8A5A6E + " " + C_9A8A72 + " " + C_5A7F8A + " " + C_8A5A6E,
      ),
      v(
        "Fresco Terra",
        C_30211B + " " + C_FCF3EA + " #725445 " + C_EFD9C6 + " " + C_B3502A + " " + C_3F6F6A + " " + C_D8A344 + " " + C_7A5A8A + " " + C_5F7F3F + " " + C_A08068 + " " + C_3F6F6A + " " + C_7A5A8A,
      ),
      v(
        "Fresco Azure",
        C_1F2A33 + " " + C_F7F9FA + " " + C_55666F + " " + C_DFE8EC + " " + C_2F6F9A + " " + C_C98A3A + " " + C_8A4A4A + " " + C_5A8A5A + " " + C_7A6AA0 + " " + C_8A98A0 + " " + C_2F6F9A + " " + C_7A6AA0,
      ),
      v(
        "Fresco Night",
        C_1A1714 + " " + C_F2ECE4 + " " + C_2C2722 + " " + C_C4B8A8 + " " + C_E0915E + " " + C_8FC0C8 + " " + C_E8C870 + " " + C_A8C088 + " " + C_D0A0C0 + " " + C_C8B8A0 + " " + C_9AD0D8 + " " + C_E0B8D8,
        { dark: true },
      ),
    ],
  },
  {
    id: "canvas",
    name: "Canvas",
    fonts: ["Raleway", "Georgia"],
    effects: "soft",
    title: { size: 4400, bold: true },
    body: { bullet: "•", bulletColor: "accent1" },
    art: ({ g }) => {
      const blob = (box, fill) => ({
        x: box[0],
        y: box[1],
        w: box[2],
        h: box[3],
        fill,
        path: [
          ["M", 0.1, 0.35],
          ["C", 0.15, 0.05, 0.55, -0.05, 0.75, 0.12],
          ["C", 0.98, 0.3, 1.02, 0.7, 0.8, 0.88],
          ["C", 0.6, 1.04, 0.2, 0.98, 0.08, 0.75],
          ["C", -0.02, 0.6, 0.06, 0.48, 0.1, 0.35],
          ["Z"],
        ],
      });
      return {
        master: [blob([-0.06, -0.12, 0.2, 0.3], "accent1/alpha=22000")],
        layouts: {
          title: {
            hideMaster: true,
            shapes: [
              blob([0.56, 0.04, 0.46, 0.8], "accent1/alpha=30000"),
              blob([0.7, 0.4, 0.32, 0.58], "accent2/alpha=40000"),
              blob([-0.08, 0.7, 0.24, 0.4], "accent3/alpha=30000"),
            ],
            placeholders: titleSlideLeft(
              g,
              [0.08, 0.2, 0.56, 0.38],
              [0.08, 0.61, 0.5, 0.18],
              5400,
            ),
          },
          secHead: {
            shapes: [blob([0.7, 0.12, 0.36, 0.7], "accent2/alpha=25000")],
          },
        },
      };
    },
    variants: [
      v(
        "Canvas",
        C_2A2A2A + " " + C_FDFBF7 + " " + C_5E5A55 + " " + C_F1ECE4 + " " + C_D1495B + " " + C_EDAE49 + " " + C_00798C + " " + C_30638E + " " + C_66A182 + " " + C_8A6A9A + " " + C_00798C + " " + C_8A6A9A,
      ),
      v(
        "Canvas Lilac",
        C_2A2533 + " " + C_FCFAFF + " " + C_625A70 + " " + C_EFE9F6 + " " + C_8A5CC2 + " " + C_E6789A + " " + C_4AA3A3 + " " + C_E8A84A + " " + C_5A7FD0 + " " + C_8A8A6A + " " + C_5A7FD0 + " " + C_8A5CC2,
      ),
      v(
        "Canvas Clay",
        C_2E241F + " " + C_FFFAF5 + " " + C_6A5A50 + " " + C_F4E8DC + " " + C_C2603A + " " + C_E8B04A + " " + C_4F8A7A + " " + C_6A6AA8 + " " + C_B85A7A + " " + C_8A7A60 + " " + C_4F6AA8 + " " + C_B85A7A,
      ),
      v(
        "Canvas Ink",
        C_18181B + " " + C_F2F0EC + " " + C_27272B + " " + C_B8B4AE + " " + C_FF7A8A + " " + C_FFC76B + " " + C_4FD0D8 + " " + C_7FB0F0 + " " + C_8FE0A8 + " " + C_D0A8E8 + " " + C_8FD0FF + " " + C_D8B0F0,
        { dark: true },
      ),
    ],
  },
  {
    id: "horizon",
    name: "Horizon",
    fonts: ["Trebuchet MS", "Verdana"],
    effects: "soft",
    title: { size: 4000 },
    body: {
      bullet: "•",
      bulletColor: "accent1",
      sizes: [2000, 1800, 1600, 1400, 1400],
    },
    art: () => ({
      background: {
        grad: [
          [0, "bg2"],
          [0.7, "bg1"],
          [1, "bg1"],
        ],
        angle: 90,
      },
      master: [hrule(0, 0.905, 1, "accent1/alpha=70000", 1.5)],
      layouts: {
        title: {
          hideMaster: true,
          background: {
            grad: [
              [0, "accent1/lumMod=60000/lumOff=40000"],
              [0.62, "bg1"],
              [1, "bg2"],
            ],
            angle: 90,
          },
          shapes: [
            hrule(0, 0.62, 1, "accent1", 2),
            rect(0, 0.62, 1, 0.38, "accent1/alpha=12000"),
          ],
        },
      },
    }),
    variants: [
      v(
        "Horizon",
        C_1D2B3A + " " + C_FFFFFF + " " + C_4F6378 + " " + C_E3EEF8 + " " + C_2B6CB0 + " " + C_F6AD55 + " " + C_38A169 + " " + C_E53E3E + " " + C_805AD5 + " #718096 " + C_2B6CB0 + " " + C_805AD5,
      ),
      v(
        "Horizon Dawn",
        C_2D2233 + " " + C_FFFBF8 + " " + C_6E5A72 + " " + C_FBE7DF + " " + C_D4547A + " " + C_F2A65A + " " + C_4A90A8 + " " + C_7A6AB8 + " " + C_5A9A6A + " " + C_9A8A8A + " " + C_4A7AA8 + " " + C_7A6AB8,
      ),
      v(
        "Horizon Desert",
        C_33261A + " " + C_FFFAF2 + " " + C_735E48 + " " + C_F7E6CC + " " + C_C2692A + " " + C_D9A03A + " " + C_5A8A9A + " " + C_9A4A3A + " " + C_6A7A4A + " " + C_8A7A6A + " " + C_3A7A9A + " " + C_7A5A8A,
      ),
      v(
        "Horizon Dusk",
        C_141A28 + " " + C_EEF1F8 + " #223050 " + C_A8B4D0 + " " + C_7F9CFF + " " + C_FFB36B + " " + C_6FD1B0 + " " + C_FF8A8A + " " + C_C3A0FF + " " + C_A0B0C8 + " " + C_9CB4FF + " " + C_D0B4FF,
        { dark: true },
      ),
    ],
  },
];

export const LEGACY_IDS = new Set(
  CATALOG.filter((t) => t.legacy).map((t) => t.id),
);
export const themeById = (id) => CATALOG.find((t) => t.id === id) || null;
export const themeByName = (name) =>
  CATALOG.find((t) => t.name === name) || null;

// ---------------------------------------------------------------------------
// Palettes: the five colors the starter slides paint with, read from a
// variant's scheme through its color map.

const luminance = (hex) =>
  hex
    .replace("#", "")
    .match(/../g)
    .map((c) => parseInt(c, 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
export const contrast = (a, b) => {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

/** `{ name, bg, ink, accent, muted, panel, onAccent }` for a scheme. */
export function paletteOf(colors, dark, name = "") {
  const bg = dark ? colors.dk1 : colors.lt1;
  const ink = dark ? colors.lt1 : colors.dk1;
  const muted = dark ? colors.lt2 : colors.dk2;
  const panel = dark ? colors.dk2 : colors.lt2;
  const accent = colors.accent1;
  const darkest = luminance(bg) < luminance(ink) ? bg : ink;
  // Text on the accent: white or the palette's dark color, whichever reads
  // (white first), else black.
  const onAccent =
    [C_FFFFFF, darkest, "#000000"].find((c) => contrast(accent, c) >= 4.5) ??
    (contrast(accent, C_FFFFFF) >= contrast(accent, darkest)
      ? C_FFFFFF
      : darkest);
  return { name, bg, ink, accent, muted, panel, onAccent };
}

/** The palette of a theme's variant. */
export function variantPalette(theme, index = 0) {
  const variant = theme.variants[index] || theme.variants[0];
  return paletteOf(variant.colors, !!variant.dark, theme.name);
}

/**
 * Palettes for the starter slides of every theme that is not one of the
 * original four, keyed by theme id, from each theme's first variant.
 */
export function paletteEntries() {
  return Object.fromEntries(
    CATALOG.filter((t) => !t.legacy).map((t) => [t.id, variantPalette(t, 0)]),
  );
}

// ---------------------------------------------------------------------------
// Fonts and color schemes offered on their own (Fonts and Colors menus).

/** Heading and body font pairs, each named for its faces. */
export const FONT_PAIRS = (() => {
  const seen = new Set();
  const out = [];
  const add = (major, minor) => {
    const key = `${major}|${minor}`;
    if (seen.has(key)) return;
    seen.add(key);
    out.push({
      name: major === minor ? major : `${major}-${minor}`,
      major,
      minor,
    });
  };
  for (const t of CATALOG) add(t.fonts[0], t.fonts[1]);
  for (const [a, b] of [
    ["Calibri", "Calibri"],
    ["Cambria", "Calibri"],
    ["Times New Roman", "Arial"],
    ["Playfair Display", "Raleway"],
    ["Impact", "Arial"],
    ["Verdana", "Verdana"],
    ["Palatino", "Palatino"],
    ["Garamond", "Garamond"],
  ])
    add(a, b);
  return out;
})();

/** Every variant's color scheme, named, for the Colors menu. */
export const COLOR_SCHEMES = CATALOG.flatMap((t) =>
  t.variants.map((variant) => ({
    name: variant.name,
    colors: variant.colors,
    dark: !!variant.dark,
  })),
);
