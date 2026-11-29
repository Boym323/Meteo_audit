-- PROPOSAL ONLY; DBA reviews on isolated MariaDB before any live application.
-- The definer is a NEW locked account. If it exists, stop and review rather
-- than silently reusing an identity with unknown grants.
CREATE USER 'gw3000_split_v2_definer'@'localhost' ACCOUNT LOCK;
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'gw3000_split_v2_definer'@'localhost';
GRANT INSERT ON `loucka_reconstruction`.`archive` TO 'gw3000_split_v2_definer'@'localhost';
DELIMITER //
CREATE DEFINER='gw3000_split_v2_definer'@'localhost'
PROCEDURE `loucka_reconstruction`.`gw3000_insert_split_v2`(IN p_timestamp BIGINT)
MODIFIES SQL DATA SQL SECURITY DEFINER
BEGIN
  IF p_timestamp IS NULL OR p_timestamp <= 1793286600 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='protected archive timestamp';
  END IF;
  -- Copy the current source row, never caller-supplied values.
  -- The caller checks all 80 fields against its captured snapshot before commit.
  INSERT INTO `loucka_reconstruction`.`archive` (`ET`,`ET24`,`GTS`,`GTSdate`,`UV`,`altimeter`,`appTemp`,`barometer`,`batteryStatus1`,`batteryStatus2`,`bgt`,`cloudbase`,`dateTime`,`dayET`,`dewpoint`,`extraHumid1`,`extraHumid2`,`extraTemp1`,`extraTemp2`,`heatindex`,`humidex`,`inDewpoint`,`inHumidity`,`inTemp`,`interval`,`lightning_Batt`,`lightning_distance`,`lightning_disturber_count`,`lightning_energy`,`lightning_noise_count`,`lightning_strike_count`,`luminosity`,`maxSolarRad`,`outEquiTemp`,`outHumAbs`,`outHumidity`,`outTemp`,`outThetaE`,`pb`,`pm25_1`,`pm25_Batt1`,`pressure`,`radiation`,`rain`,`rainDur`,`rainRate`,`seasonGDD`,`soilMoist1`,`soilMoistBatt1`,`soilTemp1`,`soilTemp2`,`soilTemp3`,`soilTemp4`,`soilTemp5`,`soilTemp6`,`soilad1`,`sunshineDur`,`sunshine_time`,`usUnits`,`vpd`,`wbgt`,`wh26_rssi`,`wh31_ch1_rssi`,`wh31_ch1_sig`,`wh31_ch2_sig`,`wh40_rssi`,`wh41_ch1_rssi`,`wh51_ch1_rssi`,`wh51_ch1_sig`,`wh57_rssi`,`windDir`,`windGust`,`windGustDir`,`windSpeed`,`windchill`,`windrun`,`ws80_batt`,`ws80_rssi`,`ws80_sig`,`yearGDD`)
    SELECT s.`ET`,s.`ET24`,s.`GTS`,s.`GTSdate`,s.`UV`,s.`altimeter`,s.`appTemp`,s.`barometer`,s.`batteryStatus1`,s.`batteryStatus2`,s.`bgt`,s.`cloudbase`,s.`dateTime`,s.`dayET`,s.`dewpoint`,s.`extraHumid1`,s.`extraHumid2`,s.`extraTemp1`,s.`extraTemp2`,s.`heatindex`,s.`humidex`,s.`inDewpoint`,s.`inHumidity`,s.`inTemp`,s.`interval`,s.`lightning_Batt`,s.`lightning_distance`,s.`lightning_disturber_count`,s.`lightning_energy`,s.`lightning_noise_count`,s.`lightning_strike_count`,s.`luminosity`,s.`maxSolarRad`,s.`outEquiTemp`,s.`outHumAbs`,s.`outHumidity`,s.`outTemp`,s.`outThetaE`,s.`pb`,s.`pm25_1`,s.`pm25_Batt1`,s.`pressure`,s.`radiation`,s.`rain`,s.`rainDur`,s.`rainRate`,s.`seasonGDD`,s.`soilMoist1`,s.`soilMoistBatt1`,s.`soilTemp1`,s.`soilTemp2`,s.`soilTemp3`,s.`soilTemp4`,s.`soilTemp5`,s.`soilTemp6`,s.`soilad1`,s.`sunshineDur`,s.`sunshine_time`,s.`usUnits`,s.`vpd`,s.`wbgt`,s.`wh26_rssi`,s.`wh31_ch1_rssi`,s.`wh31_ch1_sig`,s.`wh31_ch2_sig`,s.`wh40_rssi`,s.`wh41_ch1_rssi`,s.`wh51_ch1_rssi`,s.`wh51_ch1_sig`,s.`wh57_rssi`,s.`windDir`,s.`windGust`,s.`windGustDir`,s.`windSpeed`,s.`windchill`,s.`windrun`,s.`ws80_batt`,s.`ws80_rssi`,s.`ws80_sig`,s.`yearGDD`
    FROM `pocasi-loucka.eu`.`archive` s
    WHERE s.`dateTime`=p_timestamp AND s.`usUnits`=16 AND s.`interval`=5
      AND (s.`ET` IS NOT NULL OR
       s.`ET24` IS NOT NULL OR
       s.`GTS` IS NOT NULL OR
       s.`GTSdate` IS NOT NULL OR
       s.`UV` IS NOT NULL OR
       s.`altimeter` IS NOT NULL OR
       s.`appTemp` IS NOT NULL OR
       s.`barometer` IS NOT NULL OR
       s.`batteryStatus1` IS NOT NULL OR
       s.`batteryStatus2` IS NOT NULL OR
       s.`bgt` IS NOT NULL OR
       s.`cloudbase` IS NOT NULL OR
       s.`dayET` IS NOT NULL OR
       s.`dewpoint` IS NOT NULL OR
       s.`extraHumid1` IS NOT NULL OR
       s.`extraHumid2` IS NOT NULL OR
       s.`extraTemp1` IS NOT NULL OR
       s.`extraTemp2` IS NOT NULL OR
       s.`heatindex` IS NOT NULL OR
       s.`humidex` IS NOT NULL OR
       s.`inDewpoint` IS NOT NULL OR
       s.`inHumidity` IS NOT NULL OR
       s.`inTemp` IS NOT NULL OR
       s.`lightning_Batt` IS NOT NULL OR
       s.`lightning_distance` IS NOT NULL OR
       s.`lightning_disturber_count` IS NOT NULL OR
       s.`lightning_energy` IS NOT NULL OR
       s.`lightning_noise_count` IS NOT NULL OR
       s.`lightning_strike_count` IS NOT NULL OR
       s.`luminosity` IS NOT NULL OR
       s.`maxSolarRad` IS NOT NULL OR
       s.`outEquiTemp` IS NOT NULL OR
       s.`outHumAbs` IS NOT NULL OR
       s.`outHumidity` IS NOT NULL OR
       s.`outTemp` IS NOT NULL OR
       s.`outThetaE` IS NOT NULL OR
       s.`pb` IS NOT NULL OR
       s.`pm25_1` IS NOT NULL OR
       s.`pm25_Batt1` IS NOT NULL OR
       s.`pressure` IS NOT NULL OR
       s.`radiation` IS NOT NULL OR
       s.`rain` IS NOT NULL OR
       s.`rainDur` IS NOT NULL OR
       s.`rainRate` IS NOT NULL OR
       s.`seasonGDD` IS NOT NULL OR
       s.`soilMoist1` IS NOT NULL OR
       s.`soilMoistBatt1` IS NOT NULL OR
       s.`soilTemp1` IS NOT NULL OR
       s.`soilTemp2` IS NOT NULL OR
       s.`soilTemp3` IS NOT NULL OR
       s.`soilTemp4` IS NOT NULL OR
       s.`soilTemp5` IS NOT NULL OR
       s.`soilTemp6` IS NOT NULL OR
       s.`soilad1` IS NOT NULL OR
       s.`sunshineDur` IS NOT NULL OR
       s.`sunshine_time` IS NOT NULL OR
       s.`vpd` IS NOT NULL OR
       s.`wbgt` IS NOT NULL OR
       s.`wh26_rssi` IS NOT NULL OR
       s.`wh31_ch1_rssi` IS NOT NULL OR
       s.`wh31_ch1_sig` IS NOT NULL OR
       s.`wh31_ch2_sig` IS NOT NULL OR
       s.`wh40_rssi` IS NOT NULL OR
       s.`wh41_ch1_rssi` IS NOT NULL OR
       s.`wh51_ch1_rssi` IS NOT NULL OR
       s.`wh51_ch1_sig` IS NOT NULL OR
       s.`wh57_rssi` IS NOT NULL OR
       s.`windDir` IS NOT NULL OR
       s.`windGust` IS NOT NULL OR
       s.`windGustDir` IS NOT NULL OR
       s.`windSpeed` IS NOT NULL OR
       s.`windchill` IS NOT NULL OR
       s.`windrun` IS NOT NULL OR
       s.`ws80_batt` IS NOT NULL OR
       s.`ws80_rssi` IS NOT NULL OR
       s.`ws80_sig` IS NOT NULL OR
       s.`yearGDD` IS NOT NULL);
  IF ROW_COUNT() <> 1 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='source row absent or invalid';
  END IF;
END//
DELIMITER ;
GRANT EXECUTE ON PROCEDURE `loucka_reconstruction`.`gw3000_insert_split_v2` TO 'gw3000_split_v2_definer'@'localhost';
-- Runtime gets EXECUTE, never direct archive INSERT. No implicit commit.
-- A routine call alone is not audit proof: reconcile detects rows without evidence.
-- Rollback: preserve evidence; DBA separately revokes runtime EXECUTE, drops
-- only this routine and the dedicated locked definer after checking dependencies.
