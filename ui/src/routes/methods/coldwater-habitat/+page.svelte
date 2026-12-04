<script lang="ts">
	import { HeaderImage } from '#lib/components/image/index.js'
	import { Alert } from '#lib/components/alert/index.js'
	import { SITE_NAME } from '#lib/config/constants.js'
</script>

<svelte:head>
	<title>Coldwater habitat | {SITE_NAME}</title>
</svelte:head>

<HeaderImage
	author="Master Unknown"
	url="https://unsplash.com/photos/rushing-stream-in-autumn-forest-jMb2T51pxBE"
>
	<enhanced:img src="#images/master-unknown-jMb2T51pxBE-unsplash.jpg" alt="" />
</HeaderImage>

<div class="page-content">
	<h1>Coldwater habitat</h1>

	<p class="mt-8">
		Coldwater habitat is a vital resource for many fish species and is especially important for
		climate refugia in a warming climate.
		<br /><br />
		We compiled information on potential coldwater habitat from available data to help identify these
		areas within this tool. We used
		<a
			href="https://www.epa.gov/national-aquatic-resource-surveys/streamcat-dataset-readme"
			target="_blank"
			rel="external"
		>
			StreamCat
		</a>
		(Hill et al. 2016) reference condition mean summer stream water temperature data associated with
		NHDPlusV2 medium resolution flowlines. We selected the coldest and cold temperature categories identified
		by The Nature Conservancy as part of the
		<a
			href="https://www.conservationgateway.org/collections/freshwater/freshwater-resilient-connected-network-biodiversity-climate-change/"
			target="_blank"
			rel="external"
		>
			TNC's Freshwater Resilient and Connected Network
		</a>
		project, which correspond to temperatures below 18° C. These data were mapped from medium resolution
		flowlines to NHDPlusHR high resolution flowlines as described below.
		<br /><br />
		These data are intended to provide a starting point for exploring and prioritizing aquatic barriers
		that may impede access to potential coldwater habitat. These should not be treated as an accurate
		assessment of actual coldwater habitat.
	</p>

	<Alert title="Warning" class="mt-8 mb-12 text-lg">
		<p class="text-base mt-2">
			Estimated coldwater habitat data should be used with caution due to inherent limitations of
			the underlying data sources and mapping methods. Specifically, StreamCat provides reference
			condition temperature estimates using a nationwide model based on stream gage data from
			1999-2008. These data are predicted values based on minimal anthropogenic alterations to
			watersheds and are not a measure of current conditions. These data are mapped at the medium
			resolution spatial scale and thus do not measure the status of many of the flowlines present
			in the NHDPlusHR high resolution dataset.
		</p>
	</Alert>

	<h2 class="mt-12">Methods</h2>

	<p class="mt-2">
		Our overall goal in these methods is to map coldwater flowlines from NHDPlusV2 medium resolution
		to NHDPlusHR high resolution flowlines.
	</p>

	<ol class="mt-4">
		<li>
			TNC staff provided mean reference condition summer mean stream temperature data from StreamCat
			attached to NHDPlusV2 flowlines. We used this version to keep this metric broadly in line with
			TNC's freshwater resilience work.
		</li>
		<li>
			Extracted NHDPlusV2 medium resolution flowlines in the coldest and cold temperature categories
			(&lt;18°C) and aggregated into a single set of flowlines for analysis. These are hereafter
			referred to as medium resolution coldwater habitat flowlines.
		</li>
		<li>
			Merged medium resolution coldwater habitat flowlines to the stream reach (REACHCODE) level.
		</li>
		<li>
			Joined medium resolution coldwater habitat flowlines to NHDPlusHR high resolution flowlines by
			REACHCODE. Any high resolution flowlines that were less than 25% different in length from the
			medium resolution flowlines and with endpoints less than 1 kilometer different between medium
			and high resolution were retained as high resolution coldwater habitat flowlines. Canals
			identified using NHD FType and name were excluded from this match. Intermittent flowlines
			identified by NHD FType were allowed to match only if their endpoints were within 250 meters
			between medium and high resolution flowlines. This helps ensure that flowlines were not
			matched for stream reaches that are in fundamentally different locations.
		</li>
		<li>
			Calculated intersecting pairs between 100 meter buffers around remaining medium resolution
			coldwater habitat flowlines and high resolution flowlines. Any high resolution flowlines where
			both endpoints were within 1 meter of the medium resolution flowlines were retained as high
			resolution coldwater habitat flowlines.
		</li>
		<li>
			Calculated the overlap between the buffer around medium resolution coldwater habitat flowlines
			and high resolution flowlines. Aggregated the total amount of overlap for each high resolution
			flowline and buffers around all associated medium resolution coldwater habitat flowlines. Any
			high resolution flowlines with &ge; 65% of their length in all associated buffers and at least
			10 meters of overlap were considered candidate high resolution coldwater flowlines.
		</li>
		<li>
			Candidate high resolution coldwater flowlines were analyzed to identify any short segments
			that are the downstream segments of high resolution flowlines (tributaries) that would not
			otherwise be included. These are typically represented as short segments that connect an
			incoming tributary from the river bank to the center line of a larger river. Any short
			segments &lt; 100 meters in length and with &ge; 65% of overlap with the buffer marked as
			artificial connectors (FType 558) were iteratively removed if they joined to an upstream
			flowline not included as coldwater habitat or candidate coldwater habitat using the steps
			above. The iterative method allowed back-pruning of these segments where they formed a chain
			of short segments that ultimlately joined to a tributary that would otherwise not be included.
			Any candidate high resolution coldwater flowlines that remained after this analysis were
			retained as high resolution coldwater habitat flowlines.
		</li>
	</ol>

	<h2 class="mt-12">Caveats</h2>

	<ul class="mt-2">
		<li>
			Data are based on modeled, reference condition stream temperatures. These data do not
			represent current conditions.
		</li>
		<li>
			There are likely errors mapping between medium resolution and high resolution flowlines. The
			above methods were created to reduce these errors. Data were visually inspected and
			quantitatively compared to ensure reasonable alignment between medium resolution and high
			resolution.
		</li>
		<li>
			Artificial paths through lakes, reservoirs, and large rivers differ quite a bit between medium
			resolution and high resolution flowlines, and could not always be matched based on either
			REACHCODE or spatial proximity.
		</li>
		<li>
			Some paths present in medium resolution flowlines are simply not present in the high
			resolution dataset. The high resolution dataset is not simply a higher-detailed version of
			medium resolution, but instead includes a remapping of the hydrology within the landscape, and
			may produce substantially different paths.
		</li>
	</ul>
</div>
