<?php
/**
 * Lead portal for a marketing person: nadevelopers.com/lead-portal/
 *
 * - Your Wix Lead Bot app pushes leads (no lead sources), sent emails, replies and calls here.
 * - A "Lead Marketer" user can see leads, phone numbers, the call script, log calls and write emails.
 * - Emails are queued here; your app picks them up and sends them from your mailbox with the usual
 *   daily limit, warm-up and tracking. Your mailbox password is never stored on this site.
 */
if (!defined('ABSPATH')) {
	exit;
}

define('NALB_DB_VERSION', '2');

function nalb_t($name) {
	global $wpdb;
	return $wpdb->prefix . 'nalb_' . $name;
}

function nalb_install_portal() {
	global $wpdb;
	require_once ABSPATH . 'wp-admin/includes/upgrade.php';
	$c = $wpdb->get_charset_collate();
	dbDelta("CREATE TABLE " . nalb_t('leads') . " (
		domain varchar(190) NOT NULL,
		name varchar(255) NOT NULL DEFAULT '',
		level varchar(20) NOT NULL DEFAULT '',
		status varchar(40) NOT NULL DEFAULT '',
		region varchar(20) NOT NULL DEFAULT '',
		category varchar(120) NOT NULL DEFAULT '',
		prio int NOT NULL DEFAULT 0,
		data longtext NOT NULL,
		updated_at datetime NOT NULL,
		PRIMARY KEY  (domain),
		KEY level (level),
		KEY region (region)
	) $c;");
	dbDelta("CREATE TABLE " . nalb_t('actions') . " (
		id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
		domain varchar(190) NOT NULL,
		user_id bigint(20) unsigned NOT NULL DEFAULT 0,
		kind varchar(20) NOT NULL,
		data longtext NOT NULL,
		created_at datetime NOT NULL,
		picked tinyint(1) NOT NULL DEFAULT 0,
		result varchar(255) NOT NULL DEFAULT '',
		PRIMARY KEY  (id),
		KEY picked (picked),
		KEY domain (domain)
	) $c;");
	dbDelta("CREATE TABLE " . nalb_t('events') . " (
		id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
		ref varchar(80) NOT NULL,
		domain varchar(190) NOT NULL,
		kind varchar(20) NOT NULL,
		data longtext NOT NULL,
		at datetime NOT NULL,
		PRIMARY KEY  (id),
		UNIQUE KEY ref (ref),
		KEY domain (domain),
		KEY kind (kind)
	) $c;");
	if (!get_role('nalb_marketer')) {
		add_role('nalb_marketer', 'Lead Marketer', array('read' => true, 'nalb_portal' => true));
	}
	$admin = get_role('administrator');
	if ($admin && !$admin->has_cap('nalb_portal')) {
		$admin->add_cap('nalb_portal');
	}
	update_option('nalb_db_version', NALB_DB_VERSION);
}

add_action('plugins_loaded', function () {
	if (get_option('nalb_db_version') !== NALB_DB_VERSION) {
		nalb_install_portal();
	}
});

/* --------------------------------------------------------------------------
 * The page itself: /lead-portal/  (no theme, never indexed or cached)
 * ------------------------------------------------------------------------ */
add_action('init', function () {
	add_rewrite_rule('^lead-portal/?$', 'index.php?nalb_portal=1', 'top');
	if (get_option('nalb_portal_rules') !== '1') {
		flush_rewrite_rules(false);
		update_option('nalb_portal_rules', '1');
	}
});
add_filter('query_vars', function ($v) {
	$v[] = 'nalb_portal';
	return $v;
});

function nalb_portal_url() {
	return home_url('/lead-portal/');
}

add_action('template_redirect', function () {
	$is = get_query_var('nalb_portal') || (isset($_GET['nalb_portal']) && $_GET['nalb_portal'] === '1');
	if (!$is) {
		return;
	}
	nocache_headers();
	header('X-Robots-Tag: noindex, nofollow', true);
	if (defined('LSCACHE_NO_CACHE') === false) {
		define('LSCACHE_NO_CACHE', true);
	}
	do_action('litespeed_control_set_nocache', 'lead portal');
	if (!is_user_logged_in()) {
		wp_safe_redirect(wp_login_url(nalb_portal_url()));
		exit;
	}
	if (!current_user_can('nalb_portal')) {
		wp_die('Your account does not have access to the lead portal.', 'Lead portal', array('response' => 403));
	}
	include NALB_DIR . 'templates/portal.php';
	exit;
});

// Marketers: land on the portal after login, keep them out of wp-admin, no admin bar.
add_filter('login_redirect', function ($to, $requested, $user) {
	if ($user instanceof WP_User && in_array('nalb_marketer', (array) $user->roles, true)) {
		return nalb_portal_url();
	}
	return $to;
}, 10, 3);
add_action('admin_init', function () {
	if (wp_doing_ajax()) {
		return;
	}
	$u = wp_get_current_user();
	if ($u && in_array('nalb_marketer', (array) $u->roles, true)) {
		wp_safe_redirect(nalb_portal_url());
		exit;
	}
});
add_filter('show_admin_bar', function ($show) {
	$u = wp_get_current_user();
	return ($u && in_array('nalb_marketer', (array) $u->roles, true)) ? false : $show;
});

/* --------------------------------------------------------------------------
 * REST
 * ------------------------------------------------------------------------ */
function nalb_marketer_can() {
	return current_user_can('nalb_portal');
}

add_action('rest_api_init', function () {
	$ns = 'nalb/v1';
	// app (owner)
	register_rest_route($ns, '/portal/leads', array('methods' => 'POST', 'callback' => 'nalb_push_leads', 'permission_callback' => 'nalb_can'));
	register_rest_route($ns, '/portal/events', array('methods' => 'POST', 'callback' => 'nalb_push_events', 'permission_callback' => 'nalb_can'));
	register_rest_route($ns, '/portal/actions', array('methods' => 'GET', 'callback' => 'nalb_get_actions', 'permission_callback' => 'nalb_can'));
	register_rest_route($ns, '/portal/ack', array('methods' => 'POST', 'callback' => 'nalb_ack_actions', 'permission_callback' => 'nalb_can'));
	register_rest_route($ns, '/portal/team', array('methods' => 'GET', 'callback' => 'nalb_team', 'permission_callback' => 'nalb_can'));
	register_rest_route($ns, '/portal/contact', array('methods' => 'POST', 'callback' => function (WP_REST_Request $req) {
		$p = preg_replace('/[^0-9+ ()-]/', '', (string) ($req->get_json_params()['phone'] ?? ''));
		update_option('nalb_phone', $p, false);
		return array('ok' => true, 'phone' => $p);
	}, 'permission_callback' => 'nalb_can'));
	// marketer
	register_rest_route($ns, '/m/leads', array('methods' => 'GET', 'callback' => 'nalb_m_leads', 'permission_callback' => 'nalb_marketer_can'));
	register_rest_route($ns, '/m/lead', array('methods' => 'GET', 'callback' => 'nalb_m_lead', 'permission_callback' => 'nalb_marketer_can'));
	register_rest_route($ns, '/m/email', array('methods' => 'POST', 'callback' => 'nalb_m_email', 'permission_callback' => 'nalb_marketer_can'));
	register_rest_route($ns, '/m/call', array('methods' => 'POST', 'callback' => 'nalb_m_call', 'permission_callback' => 'nalb_marketer_can'));
	register_rest_route($ns, '/m/note', array('methods' => 'POST', 'callback' => 'nalb_m_note', 'permission_callback' => 'nalb_marketer_can'));
	register_rest_route($ns, '/m/replies', array('methods' => 'GET', 'callback' => 'nalb_m_replies', 'permission_callback' => 'nalb_marketer_can'));
	register_rest_route($ns, '/m/me', array('methods' => 'GET', 'callback' => 'nalb_m_me', 'permission_callback' => 'nalb_marketer_can'));
	// owner on the phone: emails waiting for approval
	register_rest_route($ns, '/portal/pending', array('methods' => 'POST', 'callback' => 'nalb_push_pending', 'permission_callback' => 'nalb_can'));
	register_rest_route($ns, '/o/pending', array('methods' => 'GET', 'callback' => 'nalb_o_pending', 'permission_callback' => 'nalb_owner_can'));
	register_rest_route($ns, '/o/decide', array('methods' => 'POST', 'callback' => 'nalb_o_decide', 'permission_callback' => 'nalb_owner_can'));
	// "Add to home screen"
	register_rest_route($ns, '/manifest', array('methods' => 'GET', 'callback' => 'nalb_manifest', 'permission_callback' => '__return_true'));
});

function nalb_owner_can() {
	return current_user_can('manage_options');
}

function nalb_manifest() {
	$icon = 'https://raw.githubusercontent.com/awaisashraf1996/wix-lead-bot/main/assets/app';
	$r = new WP_REST_Response(array(
		'name' => 'NA Lead Bot', 'short_name' => 'Lead Bot', 'start_url' => nalb_portal_url(),
		'scope' => nalb_portal_url(), 'display' => 'standalone', 'background_color' => '#16212D', 'theme_color' => '#16212D',
		'icons' => array(array('src' => $icon . '192.png', 'sizes' => '192x192', 'type' => 'image/png'),
			array('src' => $icon . '512.png', 'sizes' => '512x512', 'type' => 'image/png')),
	));
	$r->header('Content-Type', 'application/manifest+json');
	return $r;
}

/* The app sends the emails waiting for your approval; you approve them on the phone. */
function nalb_push_pending(WP_REST_Request $req) {
	global $wpdb;
	$t = nalb_t('events');
	$wpdb->query("DELETE FROM $t WHERE kind='pending'");
	$n = 0;
	foreach ((array) ($req->get_json_params()['items'] ?? array()) as $e) {
		$id = (int) ($e['id'] ?? 0);
		if (!$id) {
			continue;
		}
		$wpdb->insert($t, array('ref' => 'pend-' . $id, 'domain' => sanitize_text_field($e['domain'] ?? ''),
			'kind' => 'pending', 'data' => wp_json_encode($e), 'at' => current_time('mysql')));
		$n++;
	}
	return array('saved' => $n);
}

function nalb_o_pending() {
	global $wpdb;
	$rows = $wpdb->get_results("SELECT e.domain, e.data, l.name FROM " . nalb_t('events') . " e LEFT JOIN " .
		nalb_t('leads') . " l ON l.domain=e.domain WHERE e.kind='pending' ORDER BY e.id LIMIT 300", ARRAY_A);
	$skip = array();     // already decided on the phone, the app hasn't picked it up yet
	foreach ($wpdb->get_col("SELECT data FROM " . nalb_t('actions') . " WHERE picked=0 AND kind IN ('approve','cancel')") as $d) {
		foreach ((array) (json_decode($d, true)['ids'] ?? array()) as $i) {
			$skip[(int) $i] = true;
		}
	}
	$out = array();
	foreach ($rows as $r) {
		$d = json_decode($r['data'], true);
		if (!is_array($d) || !empty($skip[(int) ($d['id'] ?? 0)])) {
			continue;
		}
		$d['name'] = !empty($d['name']) ? $d['name'] : ($r['name'] ?: $r['domain']);
		$out[] = $d;
	}
	return array('items' => $out);
}

function nalb_o_decide(WP_REST_Request $req) {
	$p = $req->get_json_params();
	$kind = ($p['decision'] ?? '') === 'cancel' ? 'cancel' : 'approve';
	$ids = array_values(array_filter(array_map('intval', (array) ($p['ids'] ?? array()))));
	if (!$ids) {
		return new WP_Error('nalb_none', 'Nothing picked.', array('status' => 400));
	}
	nalb_add_action('-', $kind, array('ids' => $ids));
	return array('ok' => true, 'n' => count($ids));
}

/* ---------- app side ---------- */
function nalb_push_leads(WP_REST_Request $req) {
	global $wpdb;
	$p = $req->get_json_params();
	$n = 0;
	foreach ((array) ($p['leads'] ?? array()) as $l) {
		$d = sanitize_text_field($l['domain'] ?? '');
		if (!$d) {
			continue;
		}
		$wpdb->replace(nalb_t('leads'), array(
			'domain' => $d,
			'name' => sanitize_text_field($l['name'] ?? $d),
			'level' => sanitize_key($l['level'] ?? ''),
			'status' => sanitize_text_field($l['status'] ?? ''),
			'region' => sanitize_text_field($l['region'] ?? ''),
			'category' => sanitize_text_field($l['category'] ?? ''),
			'prio' => (int) ($l['prio'] ?? 0),
			'data' => wp_json_encode($l),
			'updated_at' => current_time('mysql'),
		));
		$n++;
	}
	$removed = 0;
	foreach ((array) ($p['remove'] ?? array()) as $d) {
		$removed += (int) $wpdb->delete(nalb_t('leads'), array('domain' => sanitize_text_field($d)));
	}
	if (!empty($p['replace_all'])) {
		$keep = array_map('sanitize_text_field', (array) $p['replace_all']);
		$all = $wpdb->get_col("SELECT domain FROM " . nalb_t('leads'));
		foreach (array_diff($all, $keep) as $d) {
			$removed += (int) $wpdb->delete(nalb_t('leads'), array('domain' => $d));
		}
	}
	return array('saved' => $n, 'removed' => $removed,
		'total' => (int) $wpdb->get_var("SELECT COUNT(*) FROM " . nalb_t('leads')));
}

function nalb_push_events(WP_REST_Request $req) {
	global $wpdb;
	update_option('nalb_portal_synced', gmdate('Y-m-d H:i:s'), false);
	$n = 0;
	foreach ((array) ($req->get_json_params()['events'] ?? array()) as $e) {
		$ref = sanitize_text_field($e['ref'] ?? '');
		if (!$ref) {
			continue;
		}
		$wpdb->replace(nalb_t('events'), array(
			'ref' => $ref,
			'domain' => sanitize_text_field($e['domain'] ?? ''),
			'kind' => sanitize_key($e['kind'] ?? ''),
			'data' => wp_json_encode($e),
			'at' => sanitize_text_field($e['at'] ?? current_time('mysql')),
		));
		$n++;
	}
	return array('saved' => $n);
}

function nalb_get_actions() {
	global $wpdb;
	$rows = $wpdb->get_results("SELECT * FROM " . nalb_t('actions') . " WHERE picked=0 ORDER BY id LIMIT 100", ARRAY_A);
	foreach ($rows as &$r) {
		$r['data'] = json_decode($r['data'], true);
		$u = get_userdata((int) $r['user_id']);
		$r['by'] = $u ? $u->display_name : 'Marketer';
	}
	return array('actions' => $rows);
}

function nalb_ack_actions(WP_REST_Request $req) {
	global $wpdb;
	$p = $req->get_json_params();
	foreach ((array) ($p['results'] ?? array()) as $id => $res) {
		$wpdb->update(nalb_t('actions'), array('picked' => 1, 'result' => substr(sanitize_text_field($res), 0, 250)),
			array('id' => (int) $id));
	}
	return array('ok' => true);
}

function nalb_team() {
	$users = get_users(array('role' => 'nalb_marketer'));
	$out = array();
	foreach ($users as $u) {
		$out[] = array('id' => $u->ID, 'name' => $u->display_name, 'login' => $u->user_login, 'email' => $u->user_email);
	}
	return array('marketers' => $out, 'portal' => nalb_portal_url(),
		'add_user' => admin_url('user-new.php'));
}

/* ---------- marketer side ---------- */
function nalb_lead_row($domain) {
	global $wpdb;
	$r = $wpdb->get_row($wpdb->prepare("SELECT * FROM " . nalb_t('leads') . " WHERE domain=%s", $domain), ARRAY_A);
	if (!$r) {
		return null;
	}
	$r['data'] = json_decode($r['data'], true);
	return $r;
}

function nalb_m_me() {
	global $wpdb;
	$u = wp_get_current_user();
	$today = current_time('Y-m-d');
	$mine = $wpdb->get_results($wpdb->prepare("SELECT kind, COUNT(*) n FROM " . nalb_t('actions') .
		" WHERE user_id=%d AND created_at >= %s GROUP BY kind", $u->ID, $today . ' 00:00:00'), ARRAY_A);
	$c = array('email' => 0, 'call' => 0);
	foreach ($mine as $m) {
		$c[$m['kind']] = (int) $m['n'];
	}
	$regions = $wpdb->get_col("SELECT DISTINCT region FROM " . nalb_t('leads') . " WHERE region<>'' ORDER BY region");
	$cats = $wpdb->get_col("SELECT DISTINCT category FROM " . nalb_t('leads') . " WHERE category<>'' ORDER BY category");
	$owner = current_user_can('manage_options');
	$pending = $owner ? (int) $wpdb->get_var("SELECT COUNT(*) FROM " . nalb_t('events') . " WHERE kind='pending'") : 0;
	return array('name' => $u->display_name, 'today' => $c, 'regions' => $regions, 'categories' => $cats,
		'owner' => $owner, 'pending' => $pending, 'synced' => get_option('nalb_portal_synced', ''),
		'total' => (int) $wpdb->get_var("SELECT COUNT(*) FROM " . nalb_t('leads')),
		'logout' => wp_logout_url(wp_login_url(nalb_portal_url())));
}

function nalb_m_leads(WP_REST_Request $req) {
	global $wpdb;
	$t = nalb_t('leads');
	$w = array('1=1');
	$args = array();
	$q = trim((string) $req->get_param('q'));
	if ($q !== '') {
		// name, website, category, email, owner, city, or phone (any format: 209-954-5110, (209) 954 5110...)
		$like = '%' . $wpdb->esc_like($q) . '%';
		$digits = preg_replace('/\D/', '', $q);
		if (strlen($digits) >= 4 && preg_match('/^[\d\s()+.\-]+$/', $q)) {
			$w[] = 'data LIKE %s';
			$args[] = '%' . $wpdb->esc_like(substr($digits, -10)) . '%';
		} else {
			$w[] = '(name LIKE %s OR domain LIKE %s OR category LIKE %s OR data LIKE %s)';
			array_push($args, $like, $like, $like, $like);
		}
	}
	foreach (array('level', 'region', 'status', 'category') as $f) {
		$v = (string) $req->get_param($f);
		if ($v !== '') {
			$w[] = "$f = %s";
			$args[] = $v;
		}
	}
	if ($req->get_param('view') === 'calls') {      // people worth ringing, best first
		$w[] = 'data LIKE %s';
		$args[] = '%"phones":["%';
		$w[] = "status NOT IN ('Do not contact','Unsubscribed','Bounced','Lost','Won')";
	}
	$page = max(1, (int) $req->get_param('page'));
	$per = 60;
	$where = implode(' AND ', $w);
	$sql_n = "SELECT COUNT(*) FROM $t WHERE $where";
	$sql = "SELECT domain, name, level, status, region, category, data FROM $t WHERE $where ORDER BY prio DESC, name LIMIT %d OFFSET %d";
	$total = (int) ($args ? $wpdb->get_var($wpdb->prepare($sql_n, $args)) : $wpdb->get_var($sql_n));
	$rows = $wpdb->get_results($wpdb->prepare($sql, array_merge($args, array($per, ($page - 1) * $per))), ARRAY_A);
	$out = array();
	foreach ($rows as $r) {
		$d = json_decode($r['data'], true);
		$out[] = array('domain' => $r['domain'], 'name' => $r['name'], 'level' => $r['level'], 'status' => $r['status'],
			'region' => $r['region'], 'category' => $r['category'], 'city' => $d['city'] ?? '',
			'phone' => $d['phones'][0] ?? '', 'email' => $d['emails'][0] ?? '', 'why' => $d['why'] ?? '',
			'viewed' => !empty($d['viewed']), 'mail' => $d['mail'] ?? '', 'called' => !empty($d['called']),
			'local_time' => $d['local_time'] ?? '', 'good_time' => !empty($d['good_time']));
	}
	return array('leads' => $out, 'total' => $total, 'page' => $page, 'pages' => max(1, (int) ceil($total / $per)));
}

function nalb_m_lead(WP_REST_Request $req) {
	global $wpdb;
	$d = sanitize_text_field((string) $req->get_param('domain'));
	$r = nalb_lead_row($d);
	if (!$r) {
		return new WP_Error('nalb_404', 'Lead not found', array('status' => 404));
	}
	$ev = $wpdb->get_results($wpdb->prepare("SELECT kind, data, at FROM " . nalb_t('events') .
		" WHERE domain=%s ORDER BY at DESC LIMIT 50", $d), ARRAY_A);
	foreach ($ev as &$e) {
		$e['data'] = json_decode($e['data'], true);
	}
	$acts = $wpdb->get_results($wpdb->prepare("SELECT id, kind, data, created_at, picked, result, user_id FROM " .
		nalb_t('actions') . " WHERE domain=%s ORDER BY id DESC LIMIT 30", $d), ARRAY_A);
	foreach ($acts as &$a) {
		$a['data'] = json_decode($a['data'], true);
		$u = get_userdata((int) $a['user_id']);
		$a['by'] = $u ? $u->display_name : '';
		unset($a['user_id']);
	}
	return array('lead' => $r['data'], 'status' => $r['status'], 'events' => $ev, 'actions' => $acts);
}

function nalb_add_action($domain, $kind, $data) {
	global $wpdb;
	$wpdb->insert(nalb_t('actions'), array(
		'domain' => $domain, 'user_id' => get_current_user_id(), 'kind' => $kind,
		'data' => wp_json_encode($data), 'created_at' => current_time('mysql'),
	));
	return (int) $wpdb->insert_id;
}

function nalb_m_email(WP_REST_Request $req) {
	$p = $req->get_json_params();
	$d = sanitize_text_field($p['domain'] ?? '');
	$r = nalb_lead_row($d);
	if (!$r) {
		return new WP_Error('nalb_404', 'Lead not found', array('status' => 404));
	}
	if (!empty($r['data']['blocked'])) {
		return new WP_Error('nalb_blocked', 'This lead must not be contacted.', array('status' => 400));
	}
	$to = strtolower(sanitize_email($p['to'] ?? ''));
	$allowed = array_map('strtolower', (array) ($r['data']['emails'] ?? array()));
	if (!$to || !in_array($to, $allowed, true)) {
		return new WP_Error('nalb_to', 'Pick one of the lead\'s own email addresses.', array('status' => 400));
	}
	$subject = sanitize_text_field($p['subject'] ?? '');
	$body = sanitize_textarea_field($p['body'] ?? '');
	if (strlen($subject) < 3 || strlen($body) < 30) {
		return new WP_Error('nalb_short', 'Write a subject and a proper message.', array('status' => 400));
	}
	$id = nalb_add_action($d, 'email', array('to' => $to, 'subject' => $subject, 'body' => $body,
		'owner' => current_user_can('manage_options')));
	return array('id' => $id, 'queued' => true);
}

function nalb_m_call(WP_REST_Request $req) {
	$p = $req->get_json_params();
	$d = sanitize_text_field($p['domain'] ?? '');
	if (!nalb_lead_row($d)) {
		return new WP_Error('nalb_404', 'Lead not found', array('status' => 404));
	}
	$ok = array('no_answer', 'voicemail', 'gatekeeper', 'call_back', 'interested', 'booked', 'not_interested', 'wrong_number', 'closed', 'do_not_call');
	$out = sanitize_key($p['outcome'] ?? '');
	if (!in_array($out, $ok, true)) {
		return new WP_Error('nalb_outcome', 'Pick how the call went.', array('status' => 400));
	}
	$cb = sanitize_text_field($p['callback_on'] ?? '');
	$id = nalb_add_action($d, 'call', array(
		'outcome' => $out, 'notes' => sanitize_textarea_field($p['notes'] ?? ''),
		'phone' => preg_replace('/\D/', '', (string) ($p['phone'] ?? '')),
		'callback_on' => preg_match('/^\d{4}-\d{2}-\d{2}$/', $cb) ? $cb : '',
	));
	return array('id' => $id);
}

function nalb_m_note(WP_REST_Request $req) {
	$p = $req->get_json_params();
	$d = sanitize_text_field($p['domain'] ?? '');
	if (!nalb_lead_row($d)) {
		return new WP_Error('nalb_404', 'Lead not found', array('status' => 404));
	}
	$note = sanitize_textarea_field($p['note'] ?? '');
	if ($note === '') {
		return new WP_Error('nalb_empty', 'Write a note.', array('status' => 400));
	}
	return array('id' => nalb_add_action($d, 'note', array('note' => $note)));
}

function nalb_m_replies() {
	global $wpdb;
	$rows = $wpdb->get_results("SELECT e.domain, e.data, e.at, l.name FROM " . nalb_t('events') . " e LEFT JOIN " .
		nalb_t('leads') . " l ON l.domain=e.domain WHERE e.kind='reply' ORDER BY e.at DESC LIMIT 100", ARRAY_A);
	foreach ($rows as &$r) {
		$r['data'] = json_decode($r['data'], true);
	}
	return array('replies' => $rows);
}
