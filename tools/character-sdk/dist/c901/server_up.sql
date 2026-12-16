-- 新增自定义天子服务端注册 SQL (星穹书姬·阿斯特蕾雅 / 10900001 / c901_01)
INSERT INTO characters (
    idx, name, attribute, role, start_grade,
    hp, atk, def, agi, cri,
    skill_1, skill_2, skill_3, skill_4, skill_5,
    view_idx
) VALUES (
    10900001, '星穹书姬·阿斯特蕾雅', 4, 3, 5,
    2380, 1120, 1060, 980, 890,
    '11040401', '25430080', '35430080', '45430080', '55430020',
    'c901_01'
) ON DUPLICATE KEY UPDATE
    name=VALUES(name), hp=VALUES(hp), atk=VALUES(atk), def=VALUES(def), agi=VALUES(agi), cri=VALUES(cri),
    skill_1=VALUES(skill_1), skill_2=VALUES(skill_2), skill_3=VALUES(skill_3), skill_4=VALUES(skill_4), skill_5=VALUES(skill_5),
    view_idx=VALUES(view_idx);
