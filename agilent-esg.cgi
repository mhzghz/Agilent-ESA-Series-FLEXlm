#!/usr/bin/perl

## --> Agilent ESG-Series FLEXlm Crypt Generator, agilent-esg.main.cgi
## --> Green Bay Professional Packet Radio, www.gbppr.net
# Host ID: 9AA2A55F
# Option: 100
# License Key: 0BD0FA63E6C9

use strict;
use warnings;
use CGI;
use Fcntl qw(:flock);
use File::Temp qw(tempdir);

$ENV{PATH} = '/bin:/usr/bin:/usr/local/bin';

$CGI::POST_MAX = 1024;
my $q = CGI->new;

print $q->header(-type => 'text/html', -charset => 'utf-8');

sub html_escape {
    my ($s) = @_;
    return '' unless defined $s;
    $s =~ s/&/&amp;/g;
    $s =~ s/</&lt;/g;
    $s =~ s/>/&gt;/g;
    $s =~ s/"/&quot;/g;
    return $s;
}

my $hostid = $q->param('hostid') // '';
my $option = $q->param('option') // '';

$hostid =~ tr/A-Za-z0-9//cd;
$option =~ tr/A-Za-z0-9//cd;

# Strict length & format checks to protect lmcryptTMOMID01.exe from overflows
$hostid = '9AA2A55F' unless $hostid =~ /^[A-Za-z0-9]{4,16}$/; # Mine
$option = '100'      unless $option =~ /^[A-Za-z0-9]{2,12}$/; # ARB Multi-Channel 3GPP and 1.0 W-CDMA

# Keep Wine state and runtime sockets inside a private www-data directory, not /tmp
my $wine_base   = '/var/www';
my $runtime_dir = "$wine_base/.xdg-runtime";
if (!-d $runtime_dir) {
    mkdir($runtime_dir, 0700) or die "Cannot create $runtime_dir: $!";
}
chmod(0700, $runtime_dir) or die "Cannot chmod $runtime_dir: $!";

$ENV{HOME}            = $wine_base;
$ENV{WINEPREFIX}      = "$wine_base/.wine";
$ENV{XDG_RUNTIME_DIR} = $runtime_dir;
$ENV{WINEDEBUG}       = '-all';
delete $ENV{WAYLAND_DISPLAY};
delete $ENV{DISPLAY};

# Atomic private temp directory outside the webroot, auto-cleaned on exit
my $workdir = tempdir('/tmp/agilent-esg-XXXXXX', CLEANUP => 1);
chdir($workdir) or die "Cannot chdir to $workdir: $!";

open(my $lic_out, '>', 'license.lic') or die "Cannot create license.lic: $!";
print {$lic_out} "FEATURE $option TMOMID01 1.0 permanent uncounted 0123456789AB VENDOR_STRING=0 HOSTID=$hostid\n";
close $lic_out;

# Serialize Wine execution across ESA and ESG CGIs to prevent WINEPREFIX races
open(my $lock_fh, '>', "$runtime_dir/wine.lock") or die "Cannot open lockfile: $!";
flock($lock_fh, LOCK_EX) or die "Cannot lock: $!";

# Redirect Wine/Xvfb output to a temp log and enforce a 25-second timeout
my $rc = do {
    open(my $oldout, '>&', \*STDOUT) or die "dup STDOUT: $!";
    open(my $olderr, '>&', \*STDERR) or die "dup STDERR: $!";
    open(STDOUT, '>', "$workdir/run.log");
    open(STDERR, '>&', \*STDOUT);
    my $status = system(
        'timeout', '25',
        '/usr/bin/xvfb-run', '-a',
        '/usr/bin/wine', '/usr/local/bin/lmcryptTMOMID01.exe', 'license.lic'
    );
    open(STDOUT, '>&', $oldout);
    open(STDERR, '>&', $olderr);
    $status;
};

flock($lock_fh, LOCK_UN);
close $lock_fh;

my $key = '';
if (open(my $lic_in, '<', 'license.lic')) {
    my $line = <$lic_in>;
    close $lic_in;
    if (defined $line) {
        my @fields = split /\s+/, $line;
        $key = $fields[6] // '';
    }
}

if ($key eq '' || $key eq '0123456789AB') {
    my $log = '';
    if (open(my $lf, '<', "$workdir/run.log")) {
        local $/;
        $log = <$lf> // '';
        close $lf;
    }
    warn "agilent-esg.cgi failed (rc=$rc): $log\n";
}

# Leave $workdir before exit so File::Temp's CLEANUP => 1 can remove it
chdir('/');

my $esc_hostid = html_escape($hostid);
my $esc_option = html_escape($option);
my $key_html   = ($key ne '' && $key ne '0123456789AB')
    ? '<font size="+2" color="blue"><tt><b>' . html_escape($key) . '</b></tt></font>'
    : '<font color="red"><b>Error: Failed to generate license key.</b></font>';

print <<"HTML";
<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN">
<html>
<head>
  <title>Results</title>
  <meta http-equiv="Content-Type" content="text/html; charset=utf-8">
</head>
<body bgcolor="#D3D3D3" text="#000000" link="blue">
<font face="Helvetica">
<center>
  <h1>Agilent ESG-Series Signal Generator<br>FLEXlm Crypt Generator Results</h1>
</center>
<blockquote>
  <b>Host ID:</b> <font color="red"><tt>$esc_hostid</tt></font><br>
  <b>Option:</b> <font color="green"><tt>$esc_option</tt></font><br>
  <b>License Key:</b> $key_html
  <pre>This is still kinda <a href="https://www.eevblog.com/forum/testgear/enabling-options-on-agilent-esa-series-e4402b-e4404b-e4405b-e4407b/">experimental</a>. No idea if it's accurate.</pre>
</blockquote>
</font>
</body>
</html>
HTML
