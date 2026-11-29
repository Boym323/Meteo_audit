-- PROPOSAL ONLY. Apply only under explicit owner approval in isolated test or later production change window.
-- The procedure compares all 80 supplied values NULL-safely to a locked source row; it never trusts session variables or caller identity semantics.
-- The allowlist is installed/maintained only by the schema owner; the locked definer can only SELECT it. The operational identity has EXECUTE only.
CREATE TABLE IF NOT EXISTS `loucka_reconstruction`.`archive_sync_authorized_timestamp` (
  `dateTime` INT NOT NULL PRIMARY KEY
) ENGINE=InnoDB;

-- Populate from proposed_gw3000_authorized_timestamps.sql before installing this routine.
-- Idempotent routine replacement preserves allowlist data. Reapply the explicit operational EXECUTE grant after rerunning this migration.
CREATE USER IF NOT EXISTS 'gw3000_sync_definer'@'localhost' ACCOUNT LOCK;
ALTER USER 'gw3000_sync_definer'@'localhost' ACCOUNT LOCK;
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'gw3000_sync_definer'@'localhost';
SET DEFAULT ROLE NONE FOR 'gw3000_sync_definer'@'localhost';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_authorized_timestamp` TO 'gw3000_sync_definer'@'localhost';
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'gw3000_sync_definer'@'localhost';
GRANT INSERT ON `loucka_reconstruction`.`archive` TO 'gw3000_sync_definer'@'localhost';
DELIMITER //
CREATE OR REPLACE DEFINER='gw3000_sync_definer'@'localhost' PROCEDURE `loucka_reconstruction`.`gw3000_insert_frozen_archive`(
  IN p_dateTime INT,
  IN p_usUnits INT,
  IN p_interval INT,
  IN p_altimeter DOUBLE,
  IN p_appTemp DOUBLE,
  IN p_barometer DOUBLE,
  IN p_batteryStatus1 DOUBLE,
  IN p_batteryStatus2 DOUBLE,
  IN p_bgt DOUBLE,
  IN p_cloudbase DOUBLE,
  IN p_dewpoint DOUBLE,
  IN p_ET DOUBLE,
  IN p_extraHumid1 DOUBLE,
  IN p_extraHumid2 DOUBLE,
  IN p_extraTemp1 DOUBLE,
  IN p_extraTemp2 DOUBLE,
  IN p_heatindex DOUBLE,
  IN p_humidex DOUBLE,
  IN p_inDewpoint DOUBLE,
  IN p_inHumidity DOUBLE,
  IN p_inTemp DOUBLE,
  IN p_lightning_Batt DOUBLE,
  IN p_lightning_distance DOUBLE,
  IN p_lightning_disturber_count DOUBLE,
  IN p_lightning_energy DOUBLE,
  IN p_lightning_noise_count DOUBLE,
  IN p_lightning_strike_count DOUBLE,
  IN p_luminosity DOUBLE,
  IN p_maxSolarRad DOUBLE,
  IN p_outHumidity DOUBLE,
  IN p_outTemp DOUBLE,
  IN p_pb DOUBLE,
  IN p_pm25_1 DOUBLE,
  IN p_pm25_Batt1 DOUBLE,
  IN p_pressure DOUBLE,
  IN p_radiation DOUBLE,
  IN p_rain DOUBLE,
  IN p_rainDur DOUBLE,
  IN p_rainRate DOUBLE,
  IN p_soilad1 DOUBLE,
  IN p_soilMoist1 DOUBLE,
  IN p_soilMoistBatt1 DOUBLE,
  IN p_soilTemp1 DOUBLE,
  IN p_soilTemp2 DOUBLE,
  IN p_soilTemp3 DOUBLE,
  IN p_soilTemp4 DOUBLE,
  IN p_soilTemp5 DOUBLE,
  IN p_soilTemp6 DOUBLE,
  IN p_sunshine_time DOUBLE,
  IN p_sunshineDur DOUBLE,
  IN p_UV DOUBLE,
  IN p_vpd DOUBLE,
  IN p_wbgt DOUBLE,
  IN p_wh26_rssi DOUBLE,
  IN p_wh31_ch1_rssi DOUBLE,
  IN p_wh31_ch1_sig DOUBLE,
  IN p_wh31_ch2_sig DOUBLE,
  IN p_wh40_rssi DOUBLE,
  IN p_wh41_ch1_rssi DOUBLE,
  IN p_wh51_ch1_rssi DOUBLE,
  IN p_wh51_ch1_sig DOUBLE,
  IN p_wh57_rssi DOUBLE,
  IN p_windchill DOUBLE,
  IN p_windDir DOUBLE,
  IN p_windGust DOUBLE,
  IN p_windGustDir DOUBLE,
  IN p_windrun DOUBLE,
  IN p_windSpeed DOUBLE,
  IN p_ws80_batt DOUBLE,
  IN p_ws80_rssi DOUBLE,
  IN p_ws80_sig DOUBLE,
  IN p_outEquiTemp DOUBLE,
  IN p_GTS DOUBLE,
  IN p_GTSdate DOUBLE,
  IN p_dayET DOUBLE,
  IN p_ET24 DOUBLE,
  IN p_yearGDD DOUBLE,
  IN p_seasonGDD DOUBLE,
  IN p_outHumAbs DOUBLE,
  IN p_outThetaE DOUBLE)
MODIFIES SQL DATA
SQL SECURITY DEFINER
BEGIN
  DECLARE v_source_ts INT DEFAULT NULL;
  DECLARE v_found TINYINT DEFAULT 1;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_found=0;
  IF p_dateTime <= 1793286600 OR p_dateTime >= 1794682801 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='timestamp outside frozen exclusive bounds';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM `loucka_reconstruction`.`archive_sync_authorized_timestamp` WHERE `dateTime`=p_dateTime) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='timestamp absent from frozen manifest allowlist';
  END IF;
  SELECT s.`dateTime` INTO v_source_ts
    FROM `pocasi-loucka.eu`.`archive` s
    WHERE s.`dateTime`=p_dateTime AND
    s.`dateTime` <=> p_dateTime AND
    s.`usUnits` <=> p_usUnits AND
    s.`interval` <=> p_interval AND
    s.`altimeter` <=> p_altimeter AND
    s.`appTemp` <=> p_appTemp AND
    s.`barometer` <=> p_barometer AND
    s.`batteryStatus1` <=> p_batteryStatus1 AND
    s.`batteryStatus2` <=> p_batteryStatus2 AND
    s.`bgt` <=> p_bgt AND
    s.`cloudbase` <=> p_cloudbase AND
    s.`dewpoint` <=> p_dewpoint AND
    s.`ET` <=> p_ET AND
    s.`extraHumid1` <=> p_extraHumid1 AND
    s.`extraHumid2` <=> p_extraHumid2 AND
    s.`extraTemp1` <=> p_extraTemp1 AND
    s.`extraTemp2` <=> p_extraTemp2 AND
    s.`heatindex` <=> p_heatindex AND
    s.`humidex` <=> p_humidex AND
    s.`inDewpoint` <=> p_inDewpoint AND
    s.`inHumidity` <=> p_inHumidity AND
    s.`inTemp` <=> p_inTemp AND
    s.`lightning_Batt` <=> p_lightning_Batt AND
    s.`lightning_distance` <=> p_lightning_distance AND
    s.`lightning_disturber_count` <=> p_lightning_disturber_count AND
    s.`lightning_energy` <=> p_lightning_energy AND
    s.`lightning_noise_count` <=> p_lightning_noise_count AND
    s.`lightning_strike_count` <=> p_lightning_strike_count AND
    s.`luminosity` <=> p_luminosity AND
    s.`maxSolarRad` <=> p_maxSolarRad AND
    s.`outHumidity` <=> p_outHumidity AND
    s.`outTemp` <=> p_outTemp AND
    s.`pb` <=> p_pb AND
    s.`pm25_1` <=> p_pm25_1 AND
    s.`pm25_Batt1` <=> p_pm25_Batt1 AND
    s.`pressure` <=> p_pressure AND
    s.`radiation` <=> p_radiation AND
    s.`rain` <=> p_rain AND
    s.`rainDur` <=> p_rainDur AND
    s.`rainRate` <=> p_rainRate AND
    s.`soilad1` <=> p_soilad1 AND
    s.`soilMoist1` <=> p_soilMoist1 AND
    s.`soilMoistBatt1` <=> p_soilMoistBatt1 AND
    s.`soilTemp1` <=> p_soilTemp1 AND
    s.`soilTemp2` <=> p_soilTemp2 AND
    s.`soilTemp3` <=> p_soilTemp3 AND
    s.`soilTemp4` <=> p_soilTemp4 AND
    s.`soilTemp5` <=> p_soilTemp5 AND
    s.`soilTemp6` <=> p_soilTemp6 AND
    s.`sunshine_time` <=> p_sunshine_time AND
    s.`sunshineDur` <=> p_sunshineDur AND
    s.`UV` <=> p_UV AND
    s.`vpd` <=> p_vpd AND
    s.`wbgt` <=> p_wbgt AND
    s.`wh26_rssi` <=> p_wh26_rssi AND
    s.`wh31_ch1_rssi` <=> p_wh31_ch1_rssi AND
    s.`wh31_ch1_sig` <=> p_wh31_ch1_sig AND
    s.`wh31_ch2_sig` <=> p_wh31_ch2_sig AND
    s.`wh40_rssi` <=> p_wh40_rssi AND
    s.`wh41_ch1_rssi` <=> p_wh41_ch1_rssi AND
    s.`wh51_ch1_rssi` <=> p_wh51_ch1_rssi AND
    s.`wh51_ch1_sig` <=> p_wh51_ch1_sig AND
    s.`wh57_rssi` <=> p_wh57_rssi AND
    s.`windchill` <=> p_windchill AND
    s.`windDir` <=> p_windDir AND
    s.`windGust` <=> p_windGust AND
    s.`windGustDir` <=> p_windGustDir AND
    s.`windrun` <=> p_windrun AND
    s.`windSpeed` <=> p_windSpeed AND
    s.`ws80_batt` <=> p_ws80_batt AND
    s.`ws80_rssi` <=> p_ws80_rssi AND
    s.`ws80_sig` <=> p_ws80_sig AND
    s.`outEquiTemp` <=> p_outEquiTemp AND
    s.`GTS` <=> p_GTS AND
    s.`GTSdate` <=> p_GTSdate AND
    s.`dayET` <=> p_dayET AND
    s.`ET24` <=> p_ET24 AND
    s.`yearGDD` <=> p_yearGDD AND
    s.`seasonGDD` <=> p_seasonGDD AND
    s.`outHumAbs` <=> p_outHumAbs AND
    s.`outThetaE` <=> p_outThetaE
    LOCK IN SHARE MODE;
  IF v_found=0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='supplied row differs from frozen source values';
  END IF;
  INSERT INTO `loucka_reconstruction`.`archive` (`dateTime`,`usUnits`,`interval`,`altimeter`,`appTemp`,`barometer`,`batteryStatus1`,`batteryStatus2`,`bgt`,`cloudbase`,`dewpoint`,`ET`,`extraHumid1`,`extraHumid2`,`extraTemp1`,`extraTemp2`,`heatindex`,`humidex`,`inDewpoint`,`inHumidity`,`inTemp`,`lightning_Batt`,`lightning_distance`,`lightning_disturber_count`,`lightning_energy`,`lightning_noise_count`,`lightning_strike_count`,`luminosity`,`maxSolarRad`,`outHumidity`,`outTemp`,`pb`,`pm25_1`,`pm25_Batt1`,`pressure`,`radiation`,`rain`,`rainDur`,`rainRate`,`soilad1`,`soilMoist1`,`soilMoistBatt1`,`soilTemp1`,`soilTemp2`,`soilTemp3`,`soilTemp4`,`soilTemp5`,`soilTemp6`,`sunshine_time`,`sunshineDur`,`UV`,`vpd`,`wbgt`,`wh26_rssi`,`wh31_ch1_rssi`,`wh31_ch1_sig`,`wh31_ch2_sig`,`wh40_rssi`,`wh41_ch1_rssi`,`wh51_ch1_rssi`,`wh51_ch1_sig`,`wh57_rssi`,`windchill`,`windDir`,`windGust`,`windGustDir`,`windrun`,`windSpeed`,`ws80_batt`,`ws80_rssi`,`ws80_sig`,`outEquiTemp`,`GTS`,`GTSdate`,`dayET`,`ET24`,`yearGDD`,`seasonGDD`,`outHumAbs`,`outThetaE`) VALUES (p_dateTime,p_usUnits,p_interval,p_altimeter,p_appTemp,p_barometer,p_batteryStatus1,p_batteryStatus2,p_bgt,p_cloudbase,p_dewpoint,p_ET,p_extraHumid1,p_extraHumid2,p_extraTemp1,p_extraTemp2,p_heatindex,p_humidex,p_inDewpoint,p_inHumidity,p_inTemp,p_lightning_Batt,p_lightning_distance,p_lightning_disturber_count,p_lightning_energy,p_lightning_noise_count,p_lightning_strike_count,p_luminosity,p_maxSolarRad,p_outHumidity,p_outTemp,p_pb,p_pm25_1,p_pm25_Batt1,p_pressure,p_radiation,p_rain,p_rainDur,p_rainRate,p_soilad1,p_soilMoist1,p_soilMoistBatt1,p_soilTemp1,p_soilTemp2,p_soilTemp3,p_soilTemp4,p_soilTemp5,p_soilTemp6,p_sunshine_time,p_sunshineDur,p_UV,p_vpd,p_wbgt,p_wh26_rssi,p_wh31_ch1_rssi,p_wh31_ch1_sig,p_wh31_ch2_sig,p_wh40_rssi,p_wh41_ch1_rssi,p_wh51_ch1_rssi,p_wh51_ch1_sig,p_wh57_rssi,p_windchill,p_windDir,p_windGust,p_windGustDir,p_windrun,p_windSpeed,p_ws80_batt,p_ws80_rssi,p_ws80_sig,p_outEquiTemp,p_GTS,p_GTSdate,p_dayET,p_ET24,p_yearGDD,p_seasonGDD,p_outHumAbs,p_outThetaE);
END//
DELIMITER ;

GRANT EXECUTE ON PROCEDURE `loucka_reconstruction`.`gw3000_insert_frozen_archive` TO 'gw3000_sync_definer'@'localhost';

-- Grant this routine to the exact dedicated operational identity only.
-- REVOKE INSERT, UPDATE, DELETE ON `loucka_reconstruction`.`archive` FROM '<sync_user>'@'<exact-host>';
-- GRANT EXECUTE ON PROCEDURE `loucka_reconstruction`.`gw3000_insert_frozen_archive` TO '<sync_user>'@'<exact-host>';
-- Weather MCP and administrative identities receive no change: no archive trigger is installed.
-- The caller transaction includes CALL, audit append, and cursor update atomically.
