DROP TABLE IF EXISTS "public"."org";
CREATE TABLE "public"."org" (
  "id" varchar(32) COLLATE "pg_catalog"."default" NOT NULL,
  "org_code" varchar(20) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "p_org_code" varchar(20) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "level" int4,
  "org_name" varchar(255) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying
)
;
COMMENT ON COLUMN "public"."org"."org_code" IS '机构代码';
COMMENT ON COLUMN "public"."org"."p_org_code" IS '上级机构代码(如果为顶级则为-1)';
COMMENT ON COLUMN "public"."org"."level" IS '1-省,2-市,3-区县,4-考点';
COMMENT ON COLUMN "public"."org"."org_name" IS '机构名称';
COMMENT ON TABLE "public"."org" IS '机构表';

-- 机构层级关系表说明:
--   完整的层级关系: 省(1) → 市(2) → 区县(3) → 考点(4)
--   查询时需要注意: 机构之间可能存在多级关系，不能只考虑直接上级
--   例如: 查询"青岛市"下的所有考点，需要先找到青岛市下属的所有区县，再找到这些区县下属的所有考点
--
-- 示例数据:
--   山东省 (level=1, org_code=370000, p_org_code=NULL)
--   青岛市 (level=2, org_code=370200, p_org_code=370000)
--   崂山区 (level=3, org_code=370212, p_org_code=370200)
--   崂山考点 (level=4, org_code=370212001, p_org_code=370212)
--
-- 跨层级查询示例:
--   查询某市下的所有考点 (需经过区县中间层级):
--     SELECT * FROM org o4
--     JOIN org o3 ON o4.p_org_code = o3.org_code
--     JOIN org o2 ON o3.p_org_code = o2.org_code
--     WHERE o2.level = 2 AND o2.org_name = '青岛市' AND o4.level = 4;
--
--   查询某省下的所有区县 (需经过市中间层级):
--     SELECT * FROM org o3
--     JOIN org o2 ON o3.p_org_code = o2.org_code
--     JOIN org o1 ON o2.p_org_code = o1.org_code
--     WHERE o1.level = 1 AND o1.org_name = '山东省' AND o3.level = 3;
--
-- 重要提示:
--   避免使用简单的IN子查询进行跨层级查询，这会导致遗漏中间层级
--   推荐使用JOIN方式明确表达完整的层级关系路径


DROP TABLE IF EXISTS "public"."verify_result";
CREATE TABLE "public"."verify_result" (
  "id" varchar(32) COLLATE "pg_catalog"."default" NOT NULL,
  "exam_code" varchar(20) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "ccm" varchar(2) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "ccmc" varchar(20) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "kmm" varchar(2) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "kmmc" varchar(20) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "org_code" varchar(20) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "org_name" varchar(255) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "kszs" int4,
  "rcrs" int4
)
;
COMMENT ON COLUMN "public"."verify_result"."exam_code" IS '考试任务编码';
COMMENT ON COLUMN "public"."verify_result"."ccm" IS '场次码';
COMMENT ON COLUMN "public"."verify_result"."ccmc" IS '场次名称';
COMMENT ON COLUMN "public"."verify_result"."kmm" IS '科目码';
COMMENT ON COLUMN "public"."verify_result"."kmmc" IS '科目名称';
COMMENT ON COLUMN "public"."verify_result"."org_code" IS '机构代码(可以为省/市/区县/考点)';
COMMENT ON COLUMN "public"."verify_result"."org_name" IS '机构名称';
COMMENT ON COLUMN "public"."verify_result"."kszs" IS '考生总数';
COMMENT ON COLUMN "public"."verify_result"."rcrs" IS '入场人数';
COMMENT ON TABLE "public"."verify_result" IS '考生入场实时分析表';
-- 考生入场实时分析表说明:
--   本表中的org_code可能对应任意级别的机构(省/市/区县/考点)
--   当需要按特定层级汇总数据时，必须关联org表以确定机构层级
--   
-- 按机构层级汇总示例:
--   查询省级汇总数据:
--     SELECT vr.exam_code, SUM(vr.kszs), SUM(vr.rcrs)
--     FROM verify_result vr
--     JOIN org o ON vr.org_code = o.org_code
--     WHERE o.level = 1
--     GROUP BY vr.exam_code;
--
--   查询某市下属所有考点的数据:
--     SELECT vr.exam_code, vr.org_name, SUM(vr.kszs), SUM(vr.rcrs)
--     FROM verify_result vr
--     JOIN org o4 ON vr.org_code = o4.org_code
--     JOIN org o3 ON o4.p_org_code = o3.org_code
--     JOIN org o2 ON o3.p_org_code = o2.org_code
--     WHERE o2.level = 2 AND o2.org_name = '青岛市'
--     GROUP BY vr.exam_code, vr.org_name;
-- 重要提示:
--   直接按org_code分组可能混合不同层级的机构数据
--   必须通过关联org表确定具体层级后再进行汇总
--
-- 使用场景:
--   实时监控考试入场情况
--   统计分析各科目、各场次的考生出勤率
--   按行政区划层级汇总考试数据
--   识别异常入场情况的地区或科目
