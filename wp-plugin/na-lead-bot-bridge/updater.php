<?php
/**
 * Keeps this plugin up to date from GitHub, so you never upload the zip by hand again.
 *  - WordPress sees new versions like any other plugin update, and installs them automatically.
 *  - Wix Lead Bot also asks the site to update itself when it syncs, so new versions land within minutes.
 */
if (!defined('ABSPATH')) {
	exit;
}

if (!defined('NALB_REPO_RAW')) {
	define('NALB_REPO_RAW', 'https://raw.githubusercontent.com/awaisashraf1996/wix-lead-bot/main/wp-plugin/');
}
define('NALB_PLUGIN_FILE', 'na-lead-bot-bridge/na-lead-bot-bridge.php');

/** Latest version on GitHub (cached for an hour). */
function nalb_remote_version($fresh = false) {
	$v = $fresh ? false : get_transient('nalb_remote_version');
	if ($v === false) {
		$r = wp_remote_get(NALB_REPO_RAW . 'na-lead-bot-bridge/na-lead-bot-bridge.php?nocache=' . time(), array('timeout' => 15));
		$v = '';
		if (!is_wp_error($r) && wp_remote_retrieve_response_code($r) === 200 &&
			preg_match('/^\s*\*\s*Version:\s*([0-9.]+)/m', wp_remote_retrieve_body($r), $m)) {
			$v = $m[1];
		}
		set_transient('nalb_remote_version', $v, $v ? HOUR_IN_SECONDS : 10 * MINUTE_IN_SECONDS);
	}
	return $v;
}

function nalb_package_url() {
	return NALB_REPO_RAW . 'na-lead-bot-bridge.zip';
}

// show the update in Plugins like any other plugin
add_filter('pre_set_site_transient_update_plugins', function ($t) {
	if (!is_object($t)) {
		return $t;
	}
	$v = nalb_remote_version();
	if ($v && version_compare($v, NALB_VERSION, '>')) {
		$t->response[NALB_PLUGIN_FILE] = (object) array(
			'slug' => 'na-lead-bot-bridge', 'plugin' => NALB_PLUGIN_FILE, 'new_version' => $v,
			'package' => nalb_package_url(), 'url' => 'https://nadevelopers.com', 'tested' => get_bloginfo('version'),
		);
	} else {
		unset($t->response[NALB_PLUGIN_FILE]);
		$t->no_update[NALB_PLUGIN_FILE] = (object) array('slug' => 'na-lead-bot-bridge', 'plugin' => NALB_PLUGIN_FILE,
			'new_version' => NALB_VERSION, 'package' => '', 'url' => 'https://nadevelopers.com');
	}
	return $t;
});

// "View details" box
add_filter('plugins_api', function ($res, $action, $args) {
	if ($action !== 'plugin_information' || ($args->slug ?? '') !== 'na-lead-bot-bridge') {
		return $res;
	}
	return (object) array('name' => 'NA Lead Bot Bridge', 'slug' => 'na-lead-bot-bridge', 'version' => nalb_remote_version(),
		'author' => 'NA Developers', 'download_link' => nalb_package_url(),
		'sections' => array('description' => 'Connects Wix Lead Bot to nadevelopers.com. Updates itself from GitHub.'));
}, 10, 3);

// WordPress's own automatic updates: always on for this plugin
add_filter('auto_update_plugin', function ($update, $item) {
	return (($item->plugin ?? '') === NALB_PLUGIN_FILE) ? true : $update;
}, 10, 2);

/** Install the newest version now. Used by the app when it syncs. */
function nalb_self_update() {
	$v = nalb_remote_version(true);
	if (!$v || !version_compare($v, NALB_VERSION, '>')) {
		return array('updated' => false, 'version' => NALB_VERSION, 'latest' => $v);
	}
	if (get_transient('nalb_updating')) {
		return array('updated' => false, 'version' => NALB_VERSION, 'latest' => $v, 'note' => 'already updating');
	}
	set_transient('nalb_updating', 1, 5 * MINUTE_IN_SECONDS);
	require_once ABSPATH . 'wp-admin/includes/file.php';
	require_once ABSPATH . 'wp-admin/includes/misc.php';
	require_once ABSPATH . 'wp-admin/includes/plugin.php';
	require_once ABSPATH . 'wp-admin/includes/class-wp-upgrader.php';
	if (!WP_Filesystem()) {
		delete_transient('nalb_updating');
		return new WP_Error('nalb_fs', "This host doesn't let WordPress write plugin files directly. Update from Plugins instead.", array('status' => 500));
	}
	$up = new Plugin_Upgrader(new Automatic_Upgrader_Skin());
	$ok = $up->install(nalb_package_url(), array('overwrite_package' => true, 'clear_update_cache' => true));
	delete_transient('nalb_updating');
	if (is_wp_error($ok) || !$ok) {
		$msg = is_wp_error($ok) ? $ok->get_error_message() : implode(' ', (array) $up->skin->get_upgrade_messages());
		return new WP_Error('nalb_update', 'Update failed: ' . $msg, array('status' => 500));
	}
	if (!is_plugin_active(NALB_PLUGIN_FILE)) {
		activate_plugin(NALB_PLUGIN_FILE);
	}
	return array('updated' => true, 'from' => NALB_VERSION, 'version' => $v);
}

add_action('rest_api_init', function () {
	register_rest_route('nalb/v1', '/portal/self-update', array('methods' => 'POST', 'callback' => 'nalb_self_update',
		'permission_callback' => function () { return current_user_can('update_plugins'); }));
	register_rest_route('nalb/v1', '/portal/version', array('methods' => 'GET',
		'callback' => function () { return array('version' => NALB_VERSION, 'latest' => nalb_remote_version()); },
		'permission_callback' => 'nalb_can'));
});
